"""Session-local error privacy and explicit database logging compatibility."""

from jobs.common.projects.models import ProjectError


def configure(db):
    db.execute("SET log_parameter_max_length_on_error=0")
    names = [
        "log_parameter_max_length",
        "log_statement",
        "log_min_duration_statement",
        "log_min_duration_sample",
        "log_transaction_sample_rate",
    ]
    values = dict(
        db.execute("SELECT name,setting FROM pg_settings WHERE name=ANY(%s)", (names,)).fetchall()
    )
    if set(values) != set(names):
        raise ProjectError("research content logging controls unavailable")
    if values["log_parameter_max_length"] != "0" and (
        values["log_statement"] != "none"
        or int(values["log_min_duration_statement"]) >= 0
        or int(values["log_min_duration_sample"]) >= 0
        or float(values["log_transaction_sample_rate"]) > 0
    ):
        raise ProjectError("research content requires parameter-safe database logging")
