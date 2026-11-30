"""Read a scalar, node and edge sets, and indexed distances."""

from pathlib import Path

from gmpldat import load


def main():
    data = load(
        Path(__file__).with_name("network.dat"),
        set_dims={"V": 1},
        param_dims={"distance": 2},
    )
    print("N_t =", data.scalar("N_t"))
    print("Nodes:", data.members("V"))
    for u, v in data.members("E"):
        print(f"{u} -> {v}: {data.params['distance'][u, v]}")


if __name__ == "__main__":
    main()
