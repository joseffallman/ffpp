from enum import IntEnum
import logging
import re
import typing

from .Network import Network

LOG = logging.getLogger(__name__)


class ConnectionStatus(IntEnum):
    DISCONNECTED = 0
    CONNECTED = 1
    CONTROL = 2


class field(object):
    def __init__(self, name, value, regex, flags=re.I):  # noqa
        self.name = name
        self.value = value

        if type(regex) is not re.Pattern:
            self.regex = re.compile(regex, flags)
        else:
            self.regex = regex

    def __repr__(self):
        return self.name


class temperatures(object):
    def __init__(self, name, temp, target=None):
        self.name = name.lower()
        self.now = float(temp)
        self.target = float(target)


class ToolHandler(object):

    def __init__(self):
        self._tools: dict[str, temperatures] = {}
        pass

    def __iter__(self):
        return iter(self._tools.values())

    def __len__(self):
        return len(self._tools)

    def get(self, name: typing.Union[str, int] = None):
        """Return named temperature or first one.

        Args:
            name (str | int, optional): Named temperature. Defaults to None.

        Returns:
            [temperatures]: Temperature object
        """
        if len(self._tools) <= 0:
            return None

        if not name:
            return list(self._tools.values())[0]

        if type(name) is int:
            return list(self._tools.values())[name]

        try:
            return self._tools[name.lower()]
        except KeyError:
            return None

    def add(self, t: temperatures):
        self._tools[t.name] = t

    def delete(self, name: str):
        return self._tools.pop(name.lower(), None)


class Printer(object):

    def __init__(self, ip, port=8899):
        # Instance Variables
        self.connected: ConnectionStatus = ConnectionStatus.DISCONNECTED
        self.network = Network(ip, port)

        # Machine info fields
        self._machine_type = field(
            "Machine Type", None, r"Machine Type\s?:\s?(.*?)\r\n")
        self._machine_name = field(
            "Machine Name", None, r"Machine Name\s?:\s?(.*?)\r\n")
        self._firmware = field(
            "Firmware", None, r"Firmware\s?:\s?(.*?)\r\n")
        self._machine_SN = field(
            "Machine SN", None, r"SN\s?:\s?(.*?)\r\n")
        self._maxX = field(
            "MaxX", None, r"X\s?:\s?(\d+)(?:\s|\r\n)")
        self._maxY = field(
            "MaxY", None, r"Y\s?:\s?(\d+)(?:\s|\r\n)")
        self._maxZ = field(
            "MaxZ", None, r"Z\s?:\s?(\d+)(?:\s|\r\n)")
        self._extruder_count = field(
            "Extruder Count", None, r"Tool Count\s?:\s?(.*?)\r\n")
        self._mac_address = field(
            "Mac Address", None, r"Mac Address\s?:\s?([0-9a-fA-F:]+)")
        self._machine_status = field(
            "Machine Status", None, r"MachineStatus\s?:\s?(.*?)\r\n")
        self._move_mode = field(
            "Move Mode", None, r"MoveMode\s?:\s?(.*?)\r\n")
        self._status = field(
            "Status", None, r"(?:\n|\A)Status\s?:\s?(.*?)\r\n")
        self._led = field(
            "LED", None, r"LED\s?:\s?(.*?)\r\n")
        self._job_file = field(
            "Current File", None, r"CurrentFile\s?:\s?(.*?)\r\n")
        self._extruder_temp = field(
           "Extruder Temp", None, r"(T(\d+))\s?:\s?(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)")
        self._bed_temp = field(
            "Bed Temp", None, r"(B)\s?:\s?(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)")
        self._print_percent = field(
            "Print Percent", None, r"byte\s?(\d+)\s?/\s?(\d+)")
        self._print_layer = field(
            "Print layer", None, r"Layer:\s?(\d+)/(\d+)")
        self._job_layers = field(
            "Print Total layer", None, r"Layer:\s?\d+/(\d+)")

        self.extruder_tools = ToolHandler()

        self.bed_tools = ToolHandler()

    async def connect(self):
        if self.connected is ConnectionStatus.DISCONNECTED:
            connected = False
            try:
                connected = await self.network.connect()
            except TimeoutError:
                raise

            if connected:
                self.connected = ConnectionStatus.CONNECTED

                await self.updateMachineInfo(disconnect=False)
                await self.update(disconnect=True)

        return True

    @property
    def machine_type(self):
        return self._machine_type.value

    @property
    def machine_name(self):
        return self._machine_name.value

    @property
    def firmware(self):
        return self._firmware.value

    @property
    def serial(self):
        return self._machine_SN.value

    @property
    def maxX(self):
        return self._maxX.value

    @property
    def maxY(self):
        return self._maxY.value

    @property
    def maxZ(self):
        return self._maxZ.value

    @property
    def extruder_count(self):
        return self._extruder_count.value

    @property
    def mac_address(self):
        return self._mac_address.value

    @property
    def machine_status(self):
        """ READY       BUILDING_FROM_SD """
        return self._machine_status.value

    @property
    def move_mode(self):
        """ READY        MOVING """
        return self._move_mode.value

    @property
    def status(self):
        """ S:1 L:0 J:0 F:0 """
        return self._status.value

    @property
    def led(self):
        """ 0       1 """
        return True if self._led.value == "1" else False

    @property
    def job_file(self):
        """ file.gx      """
        return self._job_file.value

    @property
    def print_percent(self):
        """ Print progress in percent as float, 0.0 - 100.0 """
        return self._print_percent.value

    @property
    def print_layer(self):
        return self._print_layer.value

    @property
    def job_layers(self):
        return self._job_layers.value

    async def updateMachineInfo(self, disconnect=True):
        if not self.connected:
            LOG.info("Machine is not connected")
            await self.connect()

        response = await self.network.sendInfoRequest(disconnect=False)
        if disconnect:
            await self.network.disconnect()
        if not response:
            raise ConnectionError("Empty response from printer")

        dataField = [
            self._machine_type,
            self._machine_name,
            self._firmware,
            self._machine_SN,
            self._maxX,
            self._maxY,
            self._maxZ,
            self._extruder_count,
            self._mac_address
        ]

        for field in dataField:
            re_result = field.regex.search(response)
            if re_result:
                field.value = re_result.group(1).strip()

    async def update(self, disconnect=True):
        if not self.connected:
            LOG.info("Machine is not connected")
            await self.connect()

        status = await self.network.sendStatusRequest(disconnect=False)
        temps = await self.network.sendTempRequest(disconnect=False)
        progress = await self.network.sendProgressRequest(disconnect=False)
        if disconnect:
            await self.network.disconnect()

        if not (status and temps and progress):
            raise ConnectionError("Empty response from printer")

        self._parseStatus(status)
        self._parseTemperatures(temps)
        self._parseProgress(progress)

    def _parseStatus(self, response: str):
        """
        'CMD M119 Received.\r\n
        Endstop: X-max:0 Y-max:0 Z-max:0\r\n
        MachineStatus: READY\r\n
        MoveMode: READY\r\n
        Status: S:1 L:0 J:0 F:0\r\n
        LED: 0\r\n
        CurrentFile: \r\n
        ok\r\n'
        """
        dataField = [
            self._machine_status,
            self._move_mode,
            self._status,
            self._led,
            self._job_file
        ]

        for field in dataField:
            re_result = field.regex.search(response)
            if re_result:
                # Padding would break comparisons like status == "READY".
                field.value = re_result.group(1).strip()

    def _parseTemperatures(self, response: str):
        """
        'CMD M105 Received.\r\nT0:210/210 T1:33/0 B:45/45\r\nok\r\n'

        Some single extruder printers (Adventurer 5M) also report T1, so
        only the extruders in "Tool Count" are used when it's known.
        """
        try:
            extruder_count = int(self.extruder_count)
        except (TypeError, ValueError):
            extruder_count = None

        for re_result in self._extruder_temp.regex.finditer(response):
            name, index, now, target = re_result.groups()
            if extruder_count is not None and int(index) >= extruder_count:
                continue
            self.extruder_tools.add(temperatures(name, now, target))

        re_result = self._bed_temp.regex.search(response)
        if re_result:
            name = re_result.group(1)
            now = re_result.group(2)
            target = re_result.group(3)
            self.bed_tools.add(temperatures(name, now, target))

    def _parseProgress(self, response: str):
        """
        'CMD M27 Received.\r\nSD printing byte 11/100\r\nLayer: 44/419\r\nok\r\n'

        The total is 100 or 1000 (Creator 3), older firmware reports the
        bytes of the file.
        """
        re_result = self._print_percent.regex.search(response)
        if re_result:
            done = int(re_result.group(1))
            total = int(re_result.group(2))
            percent = done * 100 / total if total else 0.0
            self._print_percent.value = round(min(percent, 100.0), 1)
        else:
            # The last value is kept, show why it doesn't change.
            LOG.debug("Unexpected progress response: %r", response)

        # Print layer and total layer.
        re_result = self._print_layer.regex.search(response)
        if re_result:
            self._print_layer.value = re_result.group(1)
            self._job_layers.value = re_result.group(2)

    async def setLed(self, state: bool, disconnect=True):
        """Set LED state.
        Args:
            state (bool): True = ON, False = OFF
            disconnect (bool): Disconnect after command. Defaults to True.
        """
        if not self.connected:
            LOG.info("Machine is not connected")
            await self.connect()

        response = await self.network.sendSetLedState(state)
        if not response:
            return
        
        self._led.value = "1" if state else "0"
        
        if disconnect:
            await self.network.disconnect()
