import os
import random

from flask import Flask, jsonify, make_response, render_template, request, send_from_directory
from redis import Redis
from rq import Queue
from rq.job import Job, JobStatus

from analyzer import StaticAnalyzer
from util import clean_dict

NUM_QUEUES = 8
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

redis_conn = Redis.from_url(REDIS_URL)
queues = [Queue(str(i), connection=redis_conn) for i in range(NUM_QUEUES)]

app = Flask(__name__)
app.url_map.strict_slashes = False


def analyze_url(url: str, previous: bool) -> dict:
    """RQ worker entrypoint: clone *url* and run static analysis."""
    from rq import get_current_job

    job = get_current_job()
    analyzer = StaticAnalyzer(url, previous, job)
    analyzer.analyze()
    return analyzer.complete_report


# Serve the SPA shell for all client-side routes
@app.route("/")
@app.route("/result/<queue_id>")
@app.route("/wait")
@app.route("/about")
def basic_pages(**kwargs):
    return make_response(render_template("index.html"))


@app.route("/api/analyzer/", methods=["POST"])
def analyzer_api():
    request_data = request.get_json(silent=True) or {}
    url = request_data.get("url")
    if not url:
        return jsonify(status="error", error="Missing 'url' field"), 400

    previous = str(request_data.get("previous", "False")).lower() in ("true", "1", "yes")
    q = random.choice(queues)
    job = q.enqueue(
        analyze_url,
        url,
        previous,
        result_ttl=5000,
        ttl=10000,
        job_timeout=10000,
    )
    job.meta["current_file"] = "still cloning"
    job.save_meta()

    data = {"status": "processing", "id": job.get_id()}
    clean_dict(data)
    return jsonify(data)


@app.route("/favicon.ico")
def favicon():
    return send_from_directory("static/img", "favicon.ico")


@app.route("/api/result/<queue_id>", methods=["GET"])
def result(queue_id: str):
    try:
        job = Job.fetch(queue_id, connection=redis_conn)
    except Exception:
        return jsonify(status="error", error="Job not found"), 404

    if job.get_status() == JobStatus.FINISHED:
        data = {"report": job.result, "status": "success"}
        clean_dict(data)
    elif job.get_status() == JobStatus.FAILED:
        error_msg = job.meta.get("error") or "Could not clone; possible RQ error."
        data = {"status": "error", "error": error_msg}
    elif job.get_status() == JobStatus.QUEUED:
        data = {"status": "queued"}
    else:
        data = {
            "current_file": job.meta.get("current_file", ""),
            "status": "processing",
        }
        clean_dict(data)

    return jsonify(data)


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=False)
