#!/usr/bin/env python
"""
Standalone database seeding script for Nada ERP.
Can be executed directly via `python seed_data.py` or `python manage.py seed_data`.
"""

import os
import sys

# Configure Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')

try:
    import django
    django.setup()
except ImportError as exc:
    raise ImportError(
        "Couldn't import Django. Make sure dependencies are installed in your virtualenv."
    ) from exc

from apps.core.seeder import run_seeder

if __name__ == '__main__':
    print("=" * 60)
    print("NADA ERP - Foundational Database Seeder")
    print("=" * 60)
    run_seeder(stdout_write=print)
