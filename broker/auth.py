"""Per-project bearer tokens: a token names one project, a project may lease only the pools that list it."""
import hmac


class Auth:
    def __init__(self, tokens, pools):
        self.tokens, self.pools = tokens, pools  # {project: token}, {pool: {"projects": [...], ...}}

    def project(self, header):
        """Project for an `Authorization: Bearer <token>` header, or None. Compares every token in constant time."""
        got = (header or "").removeprefix("Bearer ").strip().encode()
        found = None
        for project, token in self.tokens.items():
            if hmac.compare_digest(got, token.encode()):
                found = project
        return found

    def allowed_pools(self, project):
        return [n for n, p in self.pools.items() if project in p["projects"]]
