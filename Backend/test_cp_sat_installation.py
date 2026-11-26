import ortools
from ortools.sat.python import cp_model


def main():
    print("=== CP-SAT INSTALLATION TEST ===")
    print("OR-Tools version:", ortools.__version__)

    # Create the optimization model
    model = cp_model.CpModel()

    # Three classes and four available time slots
    lecture_a = model.NewIntVar(0, 3, "lecture_a")
    lecture_b = model.NewIntVar(0, 3, "lecture_b")
    lab_a = model.NewIntVar(0, 3, "lab_a")

    # Hard constraint: no overlapping classes
    model.AddAllDifferent([
        lecture_a,
        lecture_b,
        lab_a
    ])

    # Hard constraint: lecture A before lab A
    model.Add(lecture_a < lab_a)

    # Objective: prefer earlier time slots
    model.Minimize(
        lecture_a + lecture_b + lab_a
    )

    # Configure solver
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42

    # Solve
    status = solver.Solve(model)

    print("Solver status:", solver.StatusName(status))

    if status != cp_model.OPTIMAL:
        raise RuntimeError("Optimal solution not found")

    a = solver.Value(lecture_a)
    b = solver.Value(lecture_b)
    lab = solver.Value(lab_a)

    slots = {
        0: "08:30 - 10:30",
        1: "10:45 - 12:45",
        2: "13:00 - 15:00",
        3: "15:15 - 17:15"
    }

    print("\nGenerated schedule:")
    print("Lecture A:", slots[a])
    print("Lecture B:", slots[b])
    print("Lab A:", slots[lab])

    # Independently validate the solution
    assert len({a, b, lab}) == 3
    assert a < lab
    assert solver.ObjectiveValue() == 3

    print("\nNo overlapping classes: PASSED")
    print("Lecture before lab: PASSED")
    print("Objective optimization: PASSED")
    print("\nCP-SAT FUNCTIONALITY TEST PASSED")


if __name__ == "__main__":
    main()