import unittest

from bot.matching import MIN_PARTICIPANTS, DrawError, create_assignments


class TestMatching(unittest.TestCase):
    def test_requires_minimum_participants(self) -> None:
        for count in range(MIN_PARTICIPANTS):
            with self.assertRaises(DrawError):
                create_assignments(list(range(1, count + 1)))

    def test_rejects_duplicates(self) -> None:
        with self.assertRaises(DrawError):
            create_assignments([1, 2, 2, 3])

    def test_valid_derangement_and_single_cycle(self) -> None:
        participants = [101, 102, 103, 104, 105, 106]
        for _ in range(50):
            assignments = create_assignments(participants)
            self.assertEqual(set(assignments.keys()), set(participants))
            self.assertEqual(set(assignments.values()), set(participants))

            # No self-assignments and no mutual 2-cycles
            for giver, receiver in assignments.items():
                self.assertNotEqual(giver, receiver)
                self.assertNotEqual(assignments[receiver], giver)

            # Verify full single cycle covers everyone
            visited = set()
            current = participants[0]
            for _ in range(len(participants)):
                visited.add(current)
                current = assignments[current]
            self.assertEqual(visited, set(participants))
            self.assertEqual(current, participants[0])


if __name__ == "__main__":
    unittest.main()
