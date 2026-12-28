"""Read-only authentication check for the configured PBL6 app backend."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'edge' / 'src'))
from pbl6_edge.mission.app_bridge import AppMissionBridge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    args = parser.parse_args()
    bridge = AppMissionBridge(args.config)
    demand = bridge.api.live_demand()
    print('PBL6 app API authenticated; live_demand=' + str(demand).lower())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
