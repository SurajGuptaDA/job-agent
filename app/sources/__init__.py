import asyncio
from . import adzuna, remotive, ats, jsearch

REGISTRY = {"adzuna": adzuna.search, "remotive": remotive.search, "ats": ats.search, "jsearch": jsearch.search}

async def search_all(query, location, days_old, min_salary, sources, limit):
    names = sources or list(REGISTRY)
    res = await asyncio.gather(*[REGISTRY[n](query, location, days_old, min_salary, limit)
                                 for n in names if n in REGISTRY], return_exceptions=True)
    jobs, errors = [], []
    for n, r in zip(names, res):
        if isinstance(r, Exception): errors.append(f"{n}: {r}")
        else: jobs += r
    return jobs, errors
