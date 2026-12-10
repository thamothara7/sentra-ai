"""Prepare synthetic filing versions and one parent report for an offline ShockLab demo."""

from sentra_api.api.deps import build_services
from sentra_api.demo_seed import seed_demo_workspace


def main() -> None:
    summary = seed_demo_workspace(build_services(), include_prices=False)
    print("DEMO DATA", summary.report_id, summary.amendment_document_version_id)


if __name__ == "__main__":
    main()
