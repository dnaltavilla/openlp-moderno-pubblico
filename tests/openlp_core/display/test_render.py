# -*- coding: utf-8 -*-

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
Test the :mod:`~openlp.core.display.render` package.
"""
import pytest
from collections import OrderedDict
from unittest.mock import MagicMock, patch

from openlp.core.display.render import compare_chord_lyric_width, find_formatting_tags, remove_tags, render_chords, \
    render_chords_for_printing, render_tags, ThemePreviewRenderer
from openlp.core.lib import ItemCapabilities
from openlp.core.lib.formattingtags import FormattingTags


@patch('openlp.core.display.render.FormattingTags.get_html_tags')
def test_remove_tags(mocked_get_tags):
    """
    Test remove_tags() method.
    """
    # GIVEN: Mocked get_html_tags() method.
    mocked_get_tags.return_value = [{
        'desc': 'Black',
        'start tag': '{b}',
        'start html': '<span style="-webkit-text-fill-color:black">',
        'end tag': '{/b}', 'end html': '</span>', 'protected': True,
        'temporary': False, 'hidden': False
    }, {
        'desc': 'Italics',
        'start tag': '{it}',
        'start html': '<em>',
        'end tag': '{/it}', 'end html': '</em>', 'protected': True,
        'temporary': False, 'hidden': False
    }, {
        'desc': 'Superscript',
        'start tag': '{su}',
        'start html': '<sup>',
        'end tag': '{/su}', 'end html': '</sup>', 'protected': True,
        'temporary': False, 'hidden': False
    }]
    string_to_pass = 'ASDF<br>foo{br}bar&nbsp;{b}black{/b} {su}1,1&nbsp;{/su}In the {it}beggining{/it}...'
    expected_string = 'ASDF\nfoo\nbar black 1,1 In the beggining...'

    # WHEN: Clean the string.
    result_string = remove_tags(string_to_pass)

    # THEN: The strings should be identical.
    assert result_string == expected_string, 'The strings should be identical'


@patch('openlp.core.display.render.FormattingTags.get_html_tags')
def test_render_tags(mocked_get_tags, settings):
    """
    Test the render_tags() method.
    """
    # GIVEN: Mocked get_html_tags() method.
    settings.setValue('songs/chord notation', 'english')
    mocked_get_tags.return_value = [
        {
            'desc': 'Black',
            'start tag': '{b}',
            'start html': '<span style="-webkit-text-fill-color:black">',
            'end tag': '{/b}', 'end html': '</span>', 'protected': True,
            'temporary': False, 'hidden': False
        },
        {
            'desc': 'Yellow',
            'start tag': '{y}',
            'start html': '<span style="-webkit-text-fill-color:yellow">',
            'end tag': '{/y}', 'end html': '</span>', 'protected': True,
            'temporary': False, 'hidden': False
        },
        {
            'desc': 'Green',
            'start tag': '{g}',
            'start html': '<span style="-webkit-text-fill-color:green">',
            'end tag': '{/g}', 'end html': '</span>', 'protected': True,
            'temporary': False, 'hidden': False
        }
    ]
    string_to_pass = '{b}black{/b}{y}yellow{/y}'
    expected_string = '<span style="-webkit-text-fill-color:black">black</span>' + \
        '<span style="-webkit-text-fill-color:yellow">yellow</span>'

    # WHEN: Replace the tags.
    result_string = render_tags(string_to_pass)

    # THEN: The strings should be identical.
    assert result_string == expected_string, 'The strings should be identical.'


def test_render_chords(settings):
    """
    Test that the rendering of chords works as expected.
    """
    # GIVEN: A lyrics-line with chords
    settings.setValue('songs/chord notation', 'english')
    text_with_chords = 'H[C]alleluya.[F] [G/B]'

    # WHEN: Expanding the chords
    text_with_rendered_chords = render_chords(text_with_chords)

    # THEN: We should get html that looks like below
    expected_html = '<span class="chordline">H<span class="chord"><span><strong>C</strong></span>' \
                    '</span>alleluya.<span class="chord"><span><strong>F</strong></span></span><span class="ws">' \
                    '&nbsp;&nbsp;</span> <span class="chord"><span><strong>G/B</strong></span></span></span>'
    assert text_with_rendered_chords == expected_html, 'The rendered chords should look as expected'


def test_render_chords_with_special_chars(settings):
    """
    Test that the rendering of chords works as expected when special chars are involved.
    """
    # GIVEN: A lyrics-line with chords
    settings.setValue('songs/chord notation', 'english')
    text_with_chords = "I[D]'M NOT MOVED BY WHAT I SEE HALLE[F]LUJA[C]H"

    # WHEN: Expanding the chords
    text_with_rendered_chords = render_tags(text_with_chords, can_render_chords=True)

    # THEN: We should get html that looks like below
    expected_html = '<span class="chordline">I<span class="chord"><span><strong>D</strong></span>' \
                    '</span>&#x27;M NOT MOVED BY WHAT I SEE HALLE<span class="chord"><span><strong>F</strong>' \
                    '</span></span>LUJA<span class="chord"><span><strong>C</strong></span></span>H</span>'
    assert text_with_rendered_chords == expected_html, 'The rendered chords should look as expected'


def test_compare_chord_lyric_short_chord():
    """
    Test that the chord/lyric comparing works.
    """
    # GIVEN: A chord and some lyric
    chord = 'C'
    lyrics = 'alleluya'

    # WHEN: Comparing the chord and lyrics
    ret = compare_chord_lyric_width(chord, lyrics)

    # THEN: The returned value should 0 because the lyric is longer than the chord
    assert ret == 0, 'The returned value should 0 because the lyric is longer than the chord'


def test_compare_chord_lyric_long_chord():
    """
    Test that the chord/lyric comparing works.
    """
    # GIVEN: A chord and some lyric
    chord = 'Gsus'
    lyrics = 'me'

    # WHEN: Comparing the chord and lyrics
    ret = compare_chord_lyric_width(chord, lyrics)

    # THEN: The returned value should 4 because the chord is longer than the lyric
    assert ret == 4, 'The returned value should 4 because the chord is longer than the lyric'


def test_render_chords_for_printing(settings):
    """
    Test that the rendering of chords for printing works as expected.
    """
    # GIVEN: A lyrics-line with chords
    settings.setValue('songs/chord notation', 'english')
    text_with_chords = '{st}[D]Amazing {r}gr[D7]ace{/r}  how [G]sweet the [D]sound  [F]{/st}'
    FormattingTags.load_tags()

    # WHEN: Expanding the chords
    text_with_rendered_chords = render_chords_for_printing(text_with_chords, '{br}')

    # THEN: We should get html that looks like below
    expected_html = '<table class="line" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td><table ' \
                    'class="segment" cellpadding="0" cellspacing="0" border="0" align="left"><tr class="chordrow">'\
                    '<td class="chord">&nbsp;</td><td class="chord">D</td></tr><tr><td class="lyrics">{st}{/st}' \
                    '</td><td class="lyrics">{st}Amazing&nbsp;{/st}</td></tr></table><table class="segment" ' \
                    'cellpadding="0" cellspacing="0" border="0" align="left"><tr class="chordrow">' \
                    '<td class="chord">&nbsp;</td><td class="chord">D7</td></tr><tr><td class="lyrics">{st}{r}gr' \
                    '{/r}{/st}</td><td class="lyrics">{r}{st}ace{/r}&nbsp;{/st}</td></tr></table><table ' \
                    'class="segment" cellpadding="0" cellspacing="0" border="0" align="left"><tr class="chordrow">'\
                    '<td class="chord">&nbsp;</td></tr><tr><td class="lyrics">{st}&nbsp;{/st}</td></tr></table>' \
                    '<table class="segment" cellpadding="0" cellspacing="0" border="0" align="left"><tr ' \
                    'class="chordrow"><td class="chord">&nbsp;</td></tr><tr><td class="lyrics">{st}how&nbsp;{/st}' \
                    '</td></tr></table><table class="segment" cellpadding="0" cellspacing="0" border="0" ' \
                    'align="left"><tr class="chordrow"><td class="chord">G</td></tr><tr><td class="lyrics">{st}' \
                    'sweet&nbsp;{/st}</td></tr></table><table class="segment" cellpadding="0" cellspacing="0" ' \
                    'border="0" align="left"><tr class="chordrow"><td class="chord">&nbsp;</td></tr><tr><td ' \
                    'class="lyrics">{st}the&nbsp;{/st}</td></tr></table><table class="segment" cellpadding="0" ' \
                    'cellspacing="0" border="0" align="left"><tr class="chordrow"><td class="chord">D</td></tr>' \
                    '<tr><td class="lyrics">{st}sound&nbsp;{/st}</td></tr></table><table class="segment" ' \
                    'cellpadding="0" cellspacing="0" border="0" align="left"><tr class="chordrow"><td ' \
                    'class="chord">&nbsp;</td></tr><tr><td class="lyrics">{st}&nbsp;{/st}</td></tr></table>' \
                    '<table class="segment" cellpadding="0" cellspacing="0" border="0" align="left"><tr ' \
                    'class="chordrow"><td class="chord">F</td></tr><tr><td class="lyrics">{st}{/st}&nbsp;</td>' \
                    '</tr></table></td></tr></table>'
    assert text_with_rendered_chords == expected_html, 'The rendered chords should look as expected!'


def test_find_formatting_tags(settings):
    """
    Test that find_formatting_tags works as expected
    """
    # GIVEN: Lyrics with formatting tags and a empty list of formatting tags
    lyrics = '{st}Amazing {r}grace{/r} how sweet the sound'
    tags = []
    FormattingTags.load_tags()

    # WHEN: Detecting active formatting tags
    active_tags = find_formatting_tags(lyrics, tags)

    # THEN: The list of active tags should contain only 'st'
    assert active_tags == ['st'], 'The list of active tags should contain only "st"'


def test_format_slide(settings):
    """
    Test that the format_slide function works as expected
    """
    # GIVEN: Renderer where no text fits on screen (force one line per slide)
    with patch('openlp.core.display.render.ThemePreviewRenderer.__init__') as init_fn:
        init_fn.return_value = None
        preview_renderer = ThemePreviewRenderer()
    lyrics = 'hello {st}test{/st}\nline two line after a {st}nice{/st} new line'
    preview_renderer._is_initialised = True
    preview_renderer.log_debug = MagicMock()
    preview_renderer._text_fits_on_slide = MagicMock(side_effect=lambda a: len(a) < 80)
    preview_renderer.force_page = False

    # WHEN: format_slide is run
    formatted_slides = preview_renderer.format_slide(lyrics, None)

    # THEN: The formatted slides should have all the text, no blank slides and formatting tags should still be there
    assert formatted_slides == ['hello {st}test{/st}', 'line two line after a {st}nice{/st} new line']


def test_format_slide_no_split(settings):
    """
    Test that the format_slide function doesn't split a slide that fits
    """
    # GIVEN: Renderer where no text fits on screen (force one line per slide)
    with patch('openlp.core.display.render.ThemePreviewRenderer.__init__') as init_fn:
        init_fn.return_value = None
        preview_renderer = ThemePreviewRenderer()
    lyrics = 'line one\n[---]\nline two'
    preview_renderer._is_initialised = True
    preview_renderer.log_debug = MagicMock()
    preview_renderer._text_fits_on_slide = MagicMock(return_value=True)
    preview_renderer.force_page = False

    # WHEN: format_slide is run
    formatted_slides = preview_renderer.format_slide(lyrics, None)

    # THEN: The formatted slides should have all the text and no blank slides
    assert formatted_slides == ['line one<br>line two']


def _get_autosize_renderer(sizes):
    """A renderer with a theme which adapts the text"""
    with patch('openlp.core.display.render.ThemePreviewRenderer.__init__', return_value=None):
        preview_renderer = ThemePreviewRenderer()
    preview_renderer._is_initialised = True
    preview_renderer.force_page = False
    preview_renderer.log_debug = MagicMock()
    preview_renderer.theme_level = None
    preview_renderer.set_theme = MagicMock()
    preview_renderer.width = preview_renderer.height = MagicMock(return_value=100)
    if sizes is not None:
        sizes = iter(sizes)
        preview_renderer.run_in_display = MagicMock(
            side_effect=lambda name, texts, action, parameters, is_sync: [next(sizes) for _ in texts])
    return preview_renderer


@pytest.mark.parametrize('autosize, name, has_no_line_breaks, expected', [
    (True, 'songs', False, 20), (False, 'songs', False, None), (True, 'bibles', False, 20),
    (True, 'bibles', True, None)])
def test_autosize(settings, autosize: bool, name: str, has_no_line_breaks: bool, expected: int):
    """The text gets smaller until half of its size, but continuous bible passages are always split"""
    preview_renderer = _get_autosize_renderer([25] * 9)
    item = MagicMock()
    item.name = name
    item.is_capable.side_effect = lambda capability: has_no_line_breaks
    item.get_theme_data.return_value = MagicMock(font_main_autosize=autosize, font_main_size=40)

    pages = preview_renderer.format_slide('One\nTwo', item)

    assert len(pages) == 1
    assert preview_renderer.smallest_size == expected
    assert preview_renderer.has_split is False


def test_recommended_size(settings):
    """The size is right for the longest verse, and there is none when a verse never fits"""
    item = MagicMock()
    assert _get_autosize_renderer([30, 24, 28]).get_recommended_size(item, ['a', 'b', 'c']) == 24
    assert _get_autosize_renderer([30, 0]).get_recommended_size(item, ['a', 'b']) == 0


def test_measures_do_not_mix(settings):
    """When another text is measured while the page answers, the first one is measured again with its theme"""
    renderer = _get_autosize_renderer(None)
    renderer.set_theme = MagicMock(side_effect=lambda *theme: setattr(renderer, 'used_theme', theme))
    shown, has_split = [], []
    renderer.smallest_size, renderer.has_split = None, True
    renderer.set_theme('first theme')

    def answer(name, texts, action, parameters, is_sync):
        assert name == 'measureTexts'
        shown.extend(texts)
        text = texts[0]
        if shown == ['first']:
            # The user does something in the meantime
            renderer.set_theme('second theme')
            renderer.smallest_size, renderer.has_split = 10, False
            assert renderer._text_fits_on_slide('second') is True
            renderer.smallest_size = 12
        has_split.append(renderer.has_split)
        return [text == 'second']

    renderer.run_in_display = answer
    assert renderer._text_fits_on_slide('first') is False
    assert shown == ['first', 'second', 'first']
    assert renderer.used_theme == ('first theme',)
    assert (renderer.smallest_size, renderer.has_split) == (None, True)


def test_answers_are_remembered(settings):
    """A text is only measured again when the theme, the size of the page or the way to show it are different"""
    renderer = _get_autosize_renderer([True, False, True, False, True])
    renderer.answers, renderer.exported_theme, renderer.smallest_size = OrderedDict(), 'one theme', None
    assert [renderer._text_fits_on_slide(text) for text in ('a', 'b', 'a', 'b')] == [True, False, True, False]
    assert renderer.run_in_display.call_count == 2
    renderer.exported_theme = 'another theme'
    assert renderer._text_fits_on_slide('b') is True
    renderer.width = MagicMock(return_value=200)
    assert renderer._text_fits_on_slide('a') is False
    renderer.is_translation_below_line = True
    assert renderer._text_fits_on_slide('a') is True
    assert renderer.run_in_display.call_count == 5


def test_unknown_answer_is_not_remembered(settings):
    """When the page has not answered in time it is asked again"""
    renderer = _get_autosize_renderer(None)
    renderer.answers, renderer.exported_theme, renderer.smallest_size = OrderedDict(), 'one theme', None
    renderer.run_in_display = MagicMock(side_effect=[None, [True]])
    assert not renderer._text_fits_on_slide('a')
    assert renderer._text_fits_on_slide('a') is True


def test_slides_are_prepared_at_once(settings):
    """The page is asked once for all the slides of a song"""
    item = MagicMock()
    item.name = 'songs'
    item.is_capable.side_effect = lambda capability: capability == ItemCapabilities.CanSoftBreak
    item.get_theme_data.return_value = MagicMock(font_main_autosize=False)
    renderer = _get_autosize_renderer([True] * 9)
    renderer.answers, renderer.exported_theme = OrderedDict(), 'one theme'
    texts = ['One\nTwo', 'Three', 'One\nTwo', 'Four\n[---]\nFive']

    renderer.prepare_slides(texts, item)

    renderer.run_in_display.assert_called_once_with('measureTexts', ['One<br>Two', 'Three', 'Four<br>Five'],
                                                    'doesContentFit', [], is_sync=True)
    assert [renderer.format_slide(text, item) for text in texts[:2]] == [['One<br>Two'], ['Three']]
    assert renderer.run_in_display.call_count == 1


def test_lines_are_kept(settings):
    """The whole song gets the size of its longest line. One which is always too long does not make the others small."""
    item = MagicMock()
    item.name = 'songs'
    item.is_capable.side_effect = lambda capability: False
    item.get_theme_data.return_value = MagicMock(font_main_autosize=False, font_main_keep_lines=True, font_main_size=40)
    renderer = _get_autosize_renderer(None)
    asked = []

    def answer(name, texts, action, parameters, is_sync):
        asked.append(parameters)
        sizes = {'a': 36, 'b': 28, 'long': 0 if len(parameters) > 1 else 33}
        return [sizes[text] for text in texts]
    renderer.run_in_display = answer

    assert renderer.format_slide('a', item) == ['a']
    assert renderer.are_lines_kept is True
    assert renderer.get_common_size(['a', 'b', 'a', 'long']) == 28
    assert renderer.get_common_size(['a', 'long']) == 33
    assert [16, True] in asked and [16] in asked


def test_lines_of_the_bible_are_not_kept(settings):
    """A passage of the Bible has no lines of its own"""
    item = MagicMock()
    item.name = 'bibles'
    item.is_capable.side_effect = lambda capability: False
    item.get_theme_data.return_value = MagicMock(font_main_autosize=False, font_main_keep_lines=True, font_main_size=40)
    renderer = _get_autosize_renderer([True] * 9)
    renderer.format_slide('One', item)
    assert renderer.are_lines_kept is False
    assert renderer.smallest_size is None
