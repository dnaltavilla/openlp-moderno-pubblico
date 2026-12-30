"""
Test the samples which come with OpenLP
"""
from openlp.core.ui.samples import get_samples, unpack_sample


def test_every_sample_is_there_and_right(tmp_path):
    """Every file of the list is there, can be unpacked and is a database"""
    samples = get_samples()
    files = samples['songs'] + [bible for group in samples['bibles'] for bible in group['translations']]
    assert len(files) >= 3
    for sample in files:
        path = tmp_path / sample['file_name']
        assert unpack_sample(sample['file_name'], path, sample['sha256']) is True
        assert path.read_bytes()[:15] == b'SQLite format 3'


def test_damaged_sample(tmp_path):
    """A file which is not the expected one is not used"""
    path = tmp_path / 'x.sqlite'
    assert unpack_sample(get_samples()['songs'][0]['file_name'], path, '0' * 64) is False
    assert not path.exists()
