import unittest

from taslab.movie import MAGIC, Movie, MovieError, inputs_sha256, runs


class MovieTests(unittest.TestCase):
    def test_round_trip_is_exact(self):
        movie = Movie((0, 1, 3, 3, 4, 0))
        self.assertEqual(Movie.decode(movie.encode()), movie)
        self.assertEqual(movie.encode(), b"taslab-movie 1\n0\n1\n3\n3\n4\n0\n")

    def test_empty_movie_round_trips(self):
        self.assertEqual(Movie.decode(Movie(()).encode()), Movie(()))

    def test_one_byte_representation_per_movie(self):
        good = Movie((1, 2)).encode()
        for bad in (
            good.replace(b"\n", b"\r\n"),          # CRLF
            good[:-1],                               # missing final newline
            good + b"\n",                            # blank trailing row
            MAGIC + b"\n01\n2\n",                    # leading zero
            MAGIC + b"\n+1\n2\n",                    # sign
            MAGIC + b"\n 1\n2\n",                    # padding
            b"taslab-movie 2\n1\n2\n",               # unknown version
            MAGIC + b"\n1\nx\n",                     # not a number
            MAGIC + b"\n-1\n",                       # negative mask
            MAGIC + b"\n4294967296\n",               # mask too wide
            b"",
        ):
            with self.subTest(bad=bad), self.assertRaises(MovieError):
                Movie.decode(bad)

    def test_hostile_rows_are_rejected_cheaply(self):
        for bad in (MAGIC + b"\n" + b"9" * 5_000_000 + b"\n",      # would be slow to convert
                    MAGIC + b"\n\xd9\xa1\n",                         # an Arabic-Indic digit
                    MAGIC + b"\n1_0\n", MAGIC + b"\n\n", MAGIC + b"\n1\n\n2\n", MAGIC + b"\n0x1\n"):
            with self.subTest(bad=bad[:24]), self.assertRaises(MovieError) as caught:
                Movie.decode(bad)
            self.assertLess(len(str(caught.exception)), 100)
        with self.assertRaises(MovieError) as caught:
            Movie((10**400,))
        self.assertLess(len(str(caught.exception)), 100)

    def test_rejects_non_integer_masks(self):
        for bad in ((1.0,), (True,), ("1",), (-1,)):
            with self.subTest(bad=bad), self.assertRaises(MovieError):
                Movie(bad)

    def test_hash_is_of_the_canonical_bytes(self):
        import hashlib
        movie = Movie((1, 1, 3))
        self.assertEqual(movie.sha256, hashlib.sha256(movie.encode()).hexdigest())
        self.assertEqual(inputs_sha256(movie.inputs), movie.sha256)

    def test_runs(self):
        self.assertEqual(runs((1, 1, 3, 0, 0, 0)), [(0, 2, 1), (2, 1, 3), (3, 3, 0)])
        self.assertEqual(runs(()), [])


if __name__ == "__main__":
    unittest.main()
