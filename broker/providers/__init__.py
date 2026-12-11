"""Provider interface: where machines come from. `terminus` (fast slots) is here; `proxmox` (elastic) is E6.2."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Machine:
    name: str
    tier: str            # fast | elastic
    pool: str | None     # image the machine holds; None is a blank slot
    host: str
    ssh_port: int
    slot: str
    user: str = "ubuntu"   # guest login; the pool's guest_user in config/pools.yml (default ubuntu)


@dataclass(frozen=True)
class Health:
    ok: bool
    failed: tuple = ()   # names of the checks that failed, in check order


class Busy(Exception):
    """The provider refused for now (deploy lock held, reset already running); try again next tick."""


class Provider:
    def machines(self) -> list[Machine]: raise NotImplementedError
    def health(self, m: Machine) -> Health: raise NotImplementedError
    def reset(self, m: Machine, image: str | None) -> str: raise NotImplementedError   # fast slots; returns a job id
    def job(self, job_id: str) -> dict: raise NotImplementedError                      # {"state": running|done|failed}
    def create(self, pool: str) -> Machine: raise NotImplementedError                  # elastic only
    def destroy(self, m: Machine) -> None: raise NotImplementedError                   # elastic only
