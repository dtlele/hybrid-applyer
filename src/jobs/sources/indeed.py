"""Indeed job source — stub. Implement when needed."""

from src.jobs.sources.base import Job, JobSource


class IndeedSource(JobSource):
    name = "indeed"

    async def goto_search(self, *, keywords: str, location: str) -> bool:
        raise NotImplementedError("Indeed source is a stub. Add your implementation here.")

    async def click_job_at_index(self, idx: int) -> bool:
        raise NotImplementedError

    async def read_job_details(self) -> Job | None:
        raise NotImplementedError

    async def click_apply_button(self) -> bool:
        raise NotImplementedError
