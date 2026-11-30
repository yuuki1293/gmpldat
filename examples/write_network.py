"""Build a data file from Python values and verify the round trip."""

import argparse
from pathlib import Path

from gmpldat import Data, dump, load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path for the generated .dat file")
    args = parser.parse_args()

    distances = {("A", "B"): 12, ("B", "C"): 15}
    nodes = [(node,) for node in ("A", "B", "C")]
    data = Data(
        sets={("V", ()): nodes, ("E", ()): list(distances)},
        params={"N_t": {(): len(nodes)}, "distance": distances},
    )

    # Change one link's distance before exporting.
    data.params["distance"]["A", "B"] = 14
    dump(data, args.output)
    restored = load(args.output)
    if restored != data:
        raise ValueError("The exported file did not round-trip")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
