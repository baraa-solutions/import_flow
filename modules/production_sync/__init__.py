"""Keep sync_policy importable without loading FastAPI or the database engine."""

__all__ = ["router"]


def __getattr__(name):
    if name == "router":
        from modules.production_sync.router import router

        globals()["router"] = router
        return router
    raise AttributeError(name)
