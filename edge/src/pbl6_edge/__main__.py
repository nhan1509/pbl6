import argparse
import logging
from pathlib import Path

from pbl6_edge.communication.hardware import preflight
from pbl6_edge.core.application import Application
from pbl6_edge.core.config import Settings
from pbl6_edge.core.device_simulator import MockDevice

LOG = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description="PBL6 edge startup")
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="----\n%(levelname)s %(message)s")
    try:
        settings = Settings.load(args.config)
        if settings.mode == "hardware":
            preflight(settings)
            LOG.info("mode=hardware preflight=complete")
        else:
            Application(MockDevice("esp"), MockDevice("uno")).run()
            LOG.info("mode=simulation startup=complete")
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        LOG.error("startup=failed reason=%s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
