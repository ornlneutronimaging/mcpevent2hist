import numpy as np
import pytest

import tdcsophiread as tdc


@pytest.fixture(params=["processHits", "process_hits_to_neutrons"])
def process(request):
    if request.param == "processHits":
        return tdc.TemporalNeutronProcessor().processHits
    return tdc.process_hits_to_neutrons


@pytest.fixture
def hits():
    vector = tdc.TDCHitVector([tdc.TDCHit() for _ in range(4)])
    array = np.asarray(tdc.hits_to_numpy_view(vector))
    array["x"] = [10, 30, 32, 50]
    array["y"] = 20
    array["tof"] = array["timestamp"] = [100, 100, 101, 101]
    array["tot"] = [20, 20, 60, 20]
    return array


@pytest.mark.parametrize("selection", [slice(None, None, 2), slice(2, None, -2)])
def test_rejects_strided_hits_without_modifying_parent(process, hits, selection):
    before = hits.copy()
    with pytest.raises(tdc.TDCProcessingError, match=r"np\.ascontiguousarray"):
        process(hits[selection])
    np.testing.assert_array_equal(hits, before)


@pytest.mark.parametrize("dtype", [[("wrong", "V20")], [("tof", "u4")], "u4"])
def test_rejects_wrong_dtype(process, dtype):
    with pytest.raises(tdc.TDCProcessingError, match="TDCHit.*by name") as error:
        process(np.zeros(4, dtype=dtype))
    assert "np.ascontiguousarray" not in str(error.value)


def test_copy_reordered_fields_by_name_preserves_positions(process, hits):
    names = ["tof", "y", "x", "timestamp", "tot", "chip_id", "cluster_id"]
    dtype = np.dtype([(name, hits.dtype[name]) for name in names], align=True)
    reordered = np.empty(hits.shape, dtype=dtype)
    for name in names:
        reordered[name] = hits[name]
    with pytest.raises(tdc.TDCProcessingError, match="by name"):
        process(reordered)

    restored = np.empty_like(hits)
    for name in restored.dtype.names:
        restored[name] = reordered[name]
    neutrons = np.asarray(process(restored))
    np.testing.assert_array_equal(neutrons["x"], [80, 252, 400])
    np.testing.assert_array_equal(neutrons["y"], [160, 160, 160])


def test_rejects_read_only_hits(process, hits):
    hits.flags.writeable = False
    with pytest.raises(tdc.TDCProcessingError, match="writable"):
        process(hits)


def test_processor_respects_offsets(hits):
    result = tdc.TemporalNeutronProcessor().processHits(hits, 1, 3)
    np.testing.assert_array_equal(np.asarray(result)["x"], [252])
    np.testing.assert_array_equal(hits["cluster_id"], [-1, 0, 0, -1])


def test_contiguous_hits_update_labels(process, hits):
    neutrons = np.asarray(process(hits))
    np.testing.assert_array_equal(neutrons["x"], [80, 252, 400])
    np.testing.assert_array_equal(neutrons["n_hits"], [1, 2, 1])
    np.testing.assert_array_equal(hits["cluster_id"], [0, 1, 1, 2])


def test_contiguous_copy_selects_only_requested_hits(process, hits):
    selected = np.ascontiguousarray(hits[::2])
    neutrons = np.asarray(process(selected))
    np.testing.assert_array_equal(neutrons["x"], [80, 256])
    np.testing.assert_array_equal(selected["cluster_id"], [0, 1])
    np.testing.assert_array_equal(hits["cluster_id"], [-1, -1, -1, -1])
