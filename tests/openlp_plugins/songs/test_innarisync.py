"""
Test the sharing of the live songs on Innari.it
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from openlp.core.common.registry import Registry
from openlp.plugins.songs.forms.innarisyncform import InnariSyncForm, get_status
from openlp.plugins.songs.lib import innarisync
from openlp.plugins.songs.lib.innari import get_linked_song_id


@pytest.mark.parametrize('comments, number', [
    ('Note: x\nhttps://innari.it/innari/?iddoc=12', 12), ('https://example.com/?1 https://innari.it/?7', 7),
    ('https://example.com/?iddoc=3', None), ('', None), (None, None)])
def test_get_linked_song_id(comments, number):
    """The address of the song is found among the other comments"""
    assert get_linked_song_id(comments) == number


@pytest.fixture()
def sync(settings, registry):
    """The sharing, which is switched on, with a page which only remembers what it was told"""
    songs = {1: MagicMock(comments='https://innari.it/innari/?iddoc=12', version_group=None),
             2: MagicMock(comments='', version_group=None)}
    songs[1].title, songs[2].title = 'Canto "uno"', 'Canto due'
    sharing = innarisync.InnariSync(MagicMock(**{'get_object.side_effect': lambda _, number: songs[number]}))
    sharing.page = MagicMock()
    sharing.is_ready = True
    yield sharing
    sharing.page = None
    sharing.finalise()


def get_scripts(sync):
    """What the page was told"""
    return [call.args[0] for call in sync.page.runJavaScript.call_args_list]


def make_item(number, name='songs'):
    """Something which goes live"""
    item = MagicMock(edit_id=number)
    item.name = name
    return [item]


def test_live_song(sync):
    """A song of the site is shared, and for anything else the group stays where it is"""
    Registry().execute('slidecontroller_live_started', make_item(1))
    assert get_scripts(sync) == ['window.openlpSync.show("12", "Canto \\"uno\\"")']
    for item in (make_item(2), make_item(1, 'bibles')):
        Registry().execute('slidecontroller_live_started', item)
        assert sync.is_other_live and sync.song[0] == 12
    assert len(get_scripts(sync)) == 1


def test_nothing_while_it_is_off(sync):
    """Without the wish of the user nothing leaves this computer"""
    page, sync.page = sync.page, None
    Registry().execute('slidecontroller_live_started', make_item(1))
    page.runJavaScript.assert_not_called()
    assert sync.song is None


@pytest.mark.parametrize('groups, expected', [([('5', 'A')], '5'), ([('5', 'A'), ('6', 'B')], '')])
def test_group(sync, settings, groups, expected):
    """A group is only chosen by itself if there is no other one"""
    settings.setValue('songs/innari sync group', '99')
    sync.on_state(json.dumps({'code': 'waiting', 'error': '', 'user': 'x',
                              'groups': [{'id': number, 'title': title} for number, title in groups]}))
    assert settings.value('songs/innari sync group') == expected and sync.state['groups'] == groups


def test_wrong_answer(sync):
    """An answer which is not understood changes nothing"""
    state = sync.state
    for answer in (None, '', '[]', '{"code": 1}'):
        sync.on_state(answer)
    assert sync.state is state


def test_form(sync, settings):
    """The form tells how it is going, and offers what helps"""
    settings.setValue('songs/innari sync group', '5')
    form = InnariSyncForm(sync)
    texts = set()
    for code in ('off', 'login', 'offline', 'refused', 'replaced', 'waiting', 'connecting', 'master'):
        sync.song = (12, 'Canto uno')
        sync.set_state({'code': code, 'error': 'x', 'user': '', 'groups': [('5', 'Coro')]})
        texts.add(form.status_label.text())
        assert form.login_button.isHidden() is (code != 'login')
        assert form.again_button.isHidden() is (code not in ('refused', 'replaced'))
    assert len(texts) == 8 and form.group_combo_box.currentData() == '5'
    assert 'Coro' in get_status(sync) and 'Canto uno' in get_status(sync)
    with patch.object(sync, 'stop') as mocked_stop:
        form.on_check_box.click()
        mocked_stop.assert_called_once_with()
    form.deleteLater()
