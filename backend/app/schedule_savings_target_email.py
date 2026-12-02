"""Run the savings-target email workflow once a minute for a short local demo."""

from datetime import datetime
from time import monotonic, sleep

from sqlalchemy.exc import SQLAlchemyError

from app.db.session import engine
from app.services.savings_target_email import (
    EmailConfigurationError,
    send_largest_savings_target,
)
from app.services.test_record_tool import SavingsTargetDataError


INTERVAL_SECONDS = 60
RUN_COUNT = 5


def main() -> int:
    print(f"Savings-target email demo: {RUN_COUNT} attempts, one per minute. Press Ctrl+C to stop.", flush=True)
    failed_runs = 0
    try:
        for run_number in range(1, RUN_COUNT + 1):
            started_at = monotonic()
            timestamp = datetime.now().astimezone().strftime("%H:%M:%S %Z")
            try:
                clients, amount = send_largest_savings_target()
                result = f"Mail server accepted the email for {', '.join(clients)} (AUD ${amount:,.2f})."
            except EmailConfigurationError as exc:
                print(exc, flush=True)
                return 1
            except SavingsTargetDataError as exc:
                failed_runs += 1
                result = str(exc)
            except SQLAlchemyError:
                failed_runs += 1
                result = "Could not read the demo savings targets from PostgreSQL."
            except OSError:
                failed_runs += 1
                result = "The mail server did not confirm sending. Check your inbox."
            print(f"{timestamp} | {run_number}/{RUN_COUNT} | {result}", flush=True)
            if run_number < RUN_COUNT:
                sleep(max(0, started_at + INTERVAL_SECONDS - monotonic()))
    except KeyboardInterrupt:
        print("\nScheduled email demo stopped.", flush=True)
        return 130
    finally:
        engine.dispose()

    print(f"Scheduled email demo finished. {RUN_COUNT - failed_runs}/{RUN_COUNT} accepted by the mail server.", flush=True)
    return int(failed_runs > 0)


if __name__ == "__main__":
    raise SystemExit(main())
