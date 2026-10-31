"""Keep one-use Google authorization codes out of development HTTP logs."""

import logging
import re
from urllib.parse import unquote


class GoogleOAuthLogFilter(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        if "/workflow/google/callback/" in unquote(message):
            record.msg = re.sub(r'\?[^\s"]*', "?[redacted]", message)
            record.args = ()
        return True
