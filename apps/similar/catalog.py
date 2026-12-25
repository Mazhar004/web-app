"""Genre matches for use when TasteDive is unavailable.

These are editorial picks. OMDb supplies the searched title's genres and the
displayed details for each pick. Years distinguish titles that share a name.
"""

from collections import Counter
from itertools import zip_longest

# Within a genre, earlier picks win ties. Tags use OMDb's genre vocabulary.
_MOVIES = (
    ("Good Will Hunting", 1997, "drama romance"),
    ("The Shawshank Redemption", 1994, "drama"),
    ("The Pursuit of Happyness", 2006, "biography drama"),
    ("Tenet", 2020, "action sci-fi thriller"),
    ("Edge of Tomorrow", 2014, "action adventure sci-fi"),
    ("The Matrix", 1999, "action sci-fi"),
    ("Inception", 2010, "action adventure sci-fi"),
    ("Dune", 2021, "action adventure drama sci-fi"),
    ("Interstellar", 2014, "adventure drama sci-fi"),
    ("The Martian", 2015, "adventure drama sci-fi"),
    ("Arrival", 2016, "drama mystery sci-fi"),
    ("The Prestige", 2006, "drama mystery sci-fi thriller"),
    ("Heat", 1995, "action crime drama"),
    ("The Batman", 2022, "action crime drama mystery"),
    ("The Dark Knight", 2008, "action crime drama thriller"),
    ("Batman Begins", 2005, "action crime drama"),
    ("Sicario", 2015, "action crime drama thriller"),
    ("No Country for Old Men", 2007, "crime drama thriller"),
    ("The Departed", 2006, "crime drama thriller"),
    ("Memories of Murder", 2003, "crime drama mystery thriller"),
    ("Knives Out", 2019, "comedy crime drama mystery"),
    ("The Menu", 2022, "comedy horror thriller"),
    ("Parasite", 2019, "comedy drama thriller"),
    ("Saltburn", 2023, "comedy drama thriller"),
    ("Get Out", 2017, "horror mystery thriller"),
    ("The Sixth Sense", 1999, "drama horror mystery thriller"),
    ("Pan's Labyrinth", 2006, "drama fantasy horror war"),
    ("It", 2017, "fantasy horror mystery"),
    ("The Others", 2001, "fantasy horror mystery thriller"),
    ("A Quiet Place", 2018, "drama horror sci-fi"),
    ("Spirited Away", 2001, "animation adventure family fantasy"),
    ("Coco", 2017, "animation adventure family music"),
    ("Toy Story", 1995, "animation adventure comedy family"),
    ("The Princess Bride", 1987, "adventure comedy family fantasy romance"),
    ("The Grand Budapest Hotel", 2014, "adventure comedy crime"),
    ("The Truman Show", 1998, "comedy drama"),
    ("The Big Sick", 2017, "comedy drama romance"),
    ("Before Sunrise", 1995, "drama romance"),
    ("La La Land", 2016, "comedy drama musical romance"),
    ("Whiplash", 2014, "drama music"),
    ("The Social Network", 2010, "biography drama"),
    ("Oppenheimer", 2023, "biography drama history"),
    ("1917", 2019, "action drama war"),
    ("Moneyball", 2011, "biography drama sport"),
    ("Free Solo", 2018, "documentary adventure sport"),
    ("The Good, the Bad and the Ugly", 1966, "adventure western"),
    ("Double Indemnity", 1944, "crime drama film-noir"),
)

_SERIES = (
    ("Mad Men", 2007, "drama"),
    ("This Is Us", 2016, "comedy drama romance"),
    ("The Bear", 2022, "comedy drama"),
    ("Dark", 2017, "crime drama mystery sci-fi thriller"),
    ("Severance", 2022, "drama mystery sci-fi thriller"),
    ("Westworld", 2016, "drama mystery sci-fi western"),
    ("The Expanse", 2015, "adventure drama mystery sci-fi"),
    ("For All Mankind", 2019, "drama sci-fi"),
    ("Lost in Space", 2018, "adventure drama family sci-fi"),
    ("Andor", 2022, "action adventure drama sci-fi"),
    ("The Mandalorian", 2019, "action adventure fantasy sci-fi"),
    ("Loki", 2021, "action adventure fantasy sci-fi"),
    ("Better Call Saul", 2015, "crime drama thriller"),
    ("Ozark", 2017, "crime drama thriller"),
    ("Breaking Bad", 2008, "crime drama thriller"),
    ("Fargo", 2014, "comedy crime drama thriller"),
    ("The Wire", 2002, "crime drama"),
    ("Daredevil", 2015, "action crime drama"),
    ("The Punisher", 2017, "action crime drama thriller"),
    ("Reacher", 2022, "action crime drama thriller"),
    ("Sherlock", 2010, "crime drama mystery"),
    ("Squid Game", 2021, "action drama mystery thriller"),
    ("Beef", 2023, "comedy drama thriller"),
    ("The White Lotus", 2021, "comedy drama mystery"),
    ("The Haunting of Hill House", 2018, "drama horror mystery"),
    ("Stranger Things", 2016, "drama fantasy horror mystery sci-fi"),
    ("Locke & Key", 2020, "drama fantasy horror mystery"),
    ("Wednesday", 2022, "comedy fantasy horror mystery"),
    ("The Last of Us", 2023, "action adventure drama horror"),
    ("Game of Thrones", 2011, "action adventure drama fantasy"),
    ("Avatar: The Last Airbender", 2005, "animation action adventure family fantasy"),
    ("Gravity Falls", 2012, "animation adventure comedy family mystery"),
    ("Bluey", 2018, "animation comedy family"),
    ("Arcane", 2021, "animation action adventure fantasy"),
    ("Ted Lasso", 2020, "comedy drama sport"),
    ("The Office", 2005, "comedy"),
    ("Friends", 1994, "comedy romance"),
    ("Fleabag", 2016, "comedy drama romance"),
    ("Normal People", 2020, "drama romance"),
    ("Glee", 2009, "comedy drama music musical"),
    ("The Crown", 2016, "biography drama history"),
    ("Band of Brothers", 2001, "drama history war"),
    ("The Last Dance", 2020, "documentary biography sport"),
    ("Planet Earth", 2006, "documentary family"),
    ("Yellowstone", 2018, "drama western"),
    ("Survivor", 2000, "adventure game-show reality-tv"),
    ("Last Week Tonight with John Oliver", 2014, "comedy news talk-show"),
)

_FREQUENCY = Counter(tag for _, _, tags in _MOVIES + _SERIES for tag in tags.split())


def matches(title: str, kind: str, genres: list[str]) -> list[tuple[str, str, int]]:
    """Return up to six genre matches, alternating types with the seed type first."""
    seed = title.strip().casefold()
    wanted = {genre.strip().casefold() for genre in genres}

    def ranked(rows, media):
        picks = []
        for name, year, tags in rows:
            candidate = tags.split()
            shared = wanted.intersection(candidate)
            if shared and name.casefold() != seed:
                # Prefer more shared genres, then distinctive genres and fewer unrelated tags.
                score = (len(shared), -sum(_FREQUENCY[tag] for tag in shared), -len(candidate))
                picks.append((score, (name, media, year)))
        picks.sort(key=lambda pair: pair[0], reverse=True)
        return [pick for _, pick in picks]

    movies = ranked(_MOVIES, "movie")
    series = ranked(_SERIES, "series")
    first, second = (series, movies) if kind == "series" else (movies, series)
    return [pick for pair in zip_longest(first, second) for pick in pair if pick][:6]
