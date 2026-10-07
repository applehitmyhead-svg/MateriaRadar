"""Elapsed time and terminal job percentages, without wall-clock waits."""
from feedstock.app.job_progress import JobProgress


def test_pause_excludes_wait_time_and_resume_continues_the_same_timer():
    now = [100.0]
    job = JobProgress(clock=lambda: now[0])
    job.start()
    job.update(2, 10)
    now[0] += 12.8
    job.pause()
    now[0] += 500
    assert job.elapsed_text == "00:00:12" and job.percent == 20
    job.resume()
    now[0] += 7.3
    job.finish(completed=True)
    now[0] += 999
    assert job.elapsed_text == "00:00:20" and job.percent == 100


def test_completion_requires_terminal_result_and_cancel_preserves_current_percentage():
    job = JobProgress()
    job.start()
    job.update(8, 8)
    assert job.percent < 100
    job.finish(completed=False)
    assert job.percent < 100
    job.update(0, 8)
    assert job.done == 8
    job.start()
    job.update(2, 8)
    job.finish(completed=False)
    assert job.percent == 25


def test_new_job_resets_completed_counts_and_long_elapsed_time():
    now = [0.0]
    job = JobProgress(clock=lambda: now[0])
    job.start()
    now[0] = 90061.9
    job.finish(completed=True)
    assert job.elapsed_text == "25:01:01"
    job.start()
    assert job.percent == 0 and job.elapsed_text == "00:00:00"
    job.update(3, 10)
    job.update(1, 10)
    assert job.percent == 30
