import asyncio
import os
import unittest

from src.ffpp.Discovery import getPrinters
from tests.const_MyPrinterIP import PRINTER_IP


class TestDiscoveryWithPrinter(unittest.IsolatedAsyncioTestCase):

    @unittest.skipIf(os.getenv("GITHUB_ACTIONS") == "true", "Requires a printer")
    async def test_discovers_configured_printer(self):
        printers = await getPrinters(asyncio.get_running_loop())

        self.assertIn(
            PRINTER_IP,
            [ip for _, ip in printers],
            f"Printer {PRINTER_IP} was not discovered; found: {printers}",
        )
