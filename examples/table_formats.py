"""Read a parameter matrix, abbreviated rows, and an indexed set."""

from gmpldat import DataError, dumps, loads

SOURCE = """
set E := A B B C;
set PathEdges[A,C,1] := (A,B) (B,C);
param distance default 0 : B C :=
    A 12 .
    B  . 15
;
param demand := A C 3;
"""


def main():
    try:
        loads(SOURCE)
    except DataError as error:
        print(error)

    data = loads(SOURCE, set_dims={"E": 2}, param_dims={"demand": 2})
    print("Path 1:", data.members("PathEdges", "A", "C", 1))
    print("Demand A -> C:", data.params["demand"]["A", "C"])
    # The missing matrix cell is omitted from the mapping.
    print("Distance A -> C:", data.params["distance"].get(
        ("A", "C"), data.defaults["distance"]
    ))
    print(dumps(data), end="")


if __name__ == "__main__":
    main()
