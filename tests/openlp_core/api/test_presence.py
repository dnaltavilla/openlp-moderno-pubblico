##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008 OpenLP Developers                                   #
# ---------------------------------------------------------------------- #
# This program is free software: you can redistribute it and/or modify   #
# it under the terms of the GNU General Public License as published by   #
# the Free Software Foundation, either version 3 of the License, or      #
# (at your option) any later version.                                    #
#                                                                        #
# This program is distributed in the hope that it will be useful,        #
# but WITHOUT ANY WARRANTY; without even the implied warranty of         #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          #
# GNU General Public License for more details.                           #
#                                                                        #
# You should have received a copy of the GNU General Public License      #
# along with this program.  If not, see <https://www.gnu.org/licenses/>. #
##########################################################################

"""
Test who is connected, with real connections
"""
import asyncio
import json
import time
from unittest.mock import patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from openlp.core.api import presence as presence_module
from openlp.core.api.devices import trust_device
from openlp.core.api.presence import CLOSING, Presence
from openlp.core.api.tab import ApiTab
from openlp.core.common.registry import Registry

PHONE = 'Mozilla/5.0 (Linux; Android 14; wv) Chrome/143'


def run(scenario):
    """Run a scenario with a server"""
    presence = Presence()

    async def main():
        async with serve(presence.handle, '127.0.0.1', 0) as server:
            address = f'ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/presence'
            await scenario(presence, lambda: connect(address, user_agent_header=PHONE, close_timeout=.2))
    asyncio.run(main())


async def enter(websocket, token=''):
    """What a page does first"""
    await websocket.send(json.dumps({'token': token}))
    assert await websocket.recv() == '1'


def test_devices_and_others(settings):
    """
    Test that a device counts once, however many pages it has open, and that the others have a name too
    """
    token = trust_device('Telefono di Anna')

    async def scenario(presence, client):
        async with client() as first, client() as second, client() as other:
            await enter(first, token)
            await enter(second, token)
            await enter(other)
            found = sorted((visitor.name, bool(visitor.device_id)) for visitor in presence.get_visitors())
            assert found == [('Android - OpenLP', False), ('Telefono di Anna', True)]
            await first.close()
            await asyncio.sleep(.1)
            assert len(presence.get_visitors()) == 2
        await asyncio.sleep(.1)
        # Whoever goes to another page does not leave
        assert len(presence.get_visitors()) == 2
        with patch.object(presence_module, 'GRACE_TIME', -1):
            assert presence.get_visitors() == []
    run(scenario)


def test_closing(settings):
    """
    Test that every page hears at once that OpenLP is closed, also the one which comes back too early
    """
    async def scenario(presence, client):
        async with client() as websocket:
            await enter(websocket)
            started = time.monotonic()
            await presence.close()
            assert time.monotonic() - started < 1
            assert await asyncio.wait_for(websocket.recv(), 1) == CLOSING
        async with client() as websocket:
            assert await asyncio.wait_for(websocket.recv(), 1) == CLOSING
    run(scenario)


def test_silence_and_nonsense(settings):
    """
    Test that a phone which says nothing any more is not there, and that nonsense does no harm
    """
    async def scenario(presence, client):
        with patch.object(presence_module, 'SILENCE_TIME', .2), patch.object(presence_module, 'GRACE_TIME', -1):
            async with client() as websocket:
                await enter(websocket)
                await asyncio.sleep(.5)
                assert presence.get_visitors() == []
        for text in ('nonsense', '[1]', '{"token": 5}', b'\xff'):
            async with client() as websocket:
                await websocket.send(text)
                await asyncio.sleep(.05)
        assert all(visitor.device_id is None for visitor in presence.get_visitors())
    run(scenario)


def test_tab(settings, registry):
    """
    Test that the settings show who is connected
    """
    Registry().set_flag('website_version', '00-00-0000')
    Registry().set_flag('no_web_server', False)
    token = trust_device('Telefono di Anna')
    trust_device('Tablet')
    presence = Presence()
    presence._enter(token, '10.0.0.2', PHONE)
    guest = presence._enter('', '10.0.0.3', PHONE)
    with patch('openlp.core.api.devicelist.presence', presence):
        tab = ApiTab(None)
        tab.device_list.load()
        texts = {tab.device_list.tree.topLevelItem(row).text(0): tab.device_list.tree.topLevelItem(row).text(2)
                 for row in range(2)}
        assert texts['Tablet'] == '' and 'Connected' in texts['Telefono di Anna']
        assert tab.device_list.online_label.text() == 'Connected now: 2\nNot in the list: Android - OpenLP'
        presence._leave(guest)
        with patch.object(presence_module, 'GRACE_TIME', -1):
            tab.device_list.show_online()
        assert tab.device_list.online_label.text() == 'Connected now: 1'
