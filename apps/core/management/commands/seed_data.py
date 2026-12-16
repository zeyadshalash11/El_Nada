from django.core.management.base import BaseCommand
from apps.core.seeder import run_seeder


class Command(BaseCommand):
    help = "Seeds database with foundational Nada ERP entities (Branch, Project, Units, Contractors, Safes, etc.)"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Starting Nada ERP database seeder..."))
        run_seeder(stdout_write=lambda msg: self.stdout.write(self.style.SUCCESS(msg)))
