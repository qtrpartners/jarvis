import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    from shared import summarize

    return (summarize,)


@app.cell
def _(summarize):
    metrics = summarize()
    assert metrics == {"mean_close": 11.5, "instrument_count": 2.0}
    metrics  # noqa: B018 - the last expression is the notebook cell output.
    return (metrics,)


if __name__ == "__main__":
    app.run()
