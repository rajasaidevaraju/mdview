"""Where the app's own folders are."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Images a document refers to by a relative path live here, and only here
MEDIA_DIR = os.path.join(PROJECT_ROOT, "media")
