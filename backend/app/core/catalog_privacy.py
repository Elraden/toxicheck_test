import logging
from urllib.parse import unquote


def is_catalog_path(path: str) -> bool:
    return unquote(path).rstrip('/') == '/api/preferences/catalog'


class CatalogAccessFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn access records: client, method, request target, HTTP version, status.
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            if is_catalog_path(args[2].partition('?')[0]):
                record.args = (*args[:2], '/api/preferences/catalog', *args[3:])
        return True
