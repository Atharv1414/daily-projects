import os

import pytest

from loyalty_data_erasure import crypto
from loyalty_data_erasure.crypto import MasterKey
from loyalty_data_erasure.errors import KeyShredded, SubjectNotFound
from loyalty_data_erasure.identifiers import Kind
from loyalty_data_erasure.keystore import Keystore


@pytest.fixture
def keys(tmp_path):
    store = Keystore(tmp_path / "keys.db", MasterKey(os.urandom(32)))
    yield store
    store.close()


def enrol(keys, **identifiers):
    return keys.enrol(
        {Kind(k): keys.master.blind_index(Kind(k), v) for k, v in identifiers.items()}
    )


def test_a_field_is_readable_only_in_its_own_place():
    key = os.urandom(32)
    blob = crypto.encrypt(key, "Ann", crypto.context("s1", "name", "P1"))
    assert crypto.decrypt(key, blob, crypto.context("s1", "name", "P1")) == "Ann"
    for elsewhere in (("s2", "name", "P1"), ("s1", "email", "P1"), ("s1", "name", "P2")):
        with pytest.raises(ValueError, match="moved"):
            crypto.decrypt(key, blob, crypto.context(*elsewhere))


def test_equal_texts_do_not_look_equal():
    key = os.urandom(32)
    assert crypto.encrypt(key, "Ann", b"x") != crypto.encrypt(key, "Ann", b"x")


def test_blind_indexes_depend_on_the_master_key_and_the_kind():
    one, two = MasterKey(b"1" * 32), MasterKey(b"2" * 32)
    assert one.blind_index(Kind.EMAIL, "a@b.c") == MasterKey(b"1" * 32).blind_index(
        Kind.EMAIL, "a@b.c"
    )
    assert one.blind_index(Kind.EMAIL, "a@b.c") != two.blind_index(Kind.EMAIL, "a@b.c")
    assert one.blind_index(Kind.EMAIL, "1") != one.blind_index(Kind.CARD, "1")


def test_the_master_key_can_come_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv(crypto.MASTER_KEY_VARIABLE, "ab" * 32)
    assert (
        MasterKey.load(tmp_path / "k").public_key == MasterKey(bytes.fromhex("ab" * 32)).public_key
    )
    assert not (tmp_path / "k").exists()


def test_the_same_email_is_the_same_person(keys):
    assert enrol(keys, email="a", card="1") == enrol(keys, email="a", card="2")


def test_a_shared_phone_does_not_join_two_people(keys):
    ann, ben = enrol(keys, email="a", phone="7"), enrol(keys, email="b", phone="7")
    assert ann != ben
    assert keys.person(ann) == [ann]
    with pytest.raises(SubjectNotFound, match="not enough"):
        keys.resolve(Kind.PHONE, "7")


def test_a_form_with_one_accounts_email_and_anothers_card_links_them(keys):
    a, b, c = enrol(keys, email="a"), enrol(keys, card="2"), enrol(keys, email="c", card="3")
    enrol(keys, email="a", card="2")
    enrol(keys, email="c", card="2")
    for identifier in ((Kind.EMAIL, "a"), (Kind.CARD, "2"), (Kind.CARD, "3")):
        assert keys.resolve(*identifier) == sorted([a, b, c])
    assert set(keys.canonical().values()) == {min(a, b, c)}


def test_a_shredded_key_is_gone_from_the_file_too(keys):
    ann = enrol(keys, email="a", card="1")
    ben = enrol(keys, email="b")
    wrapped = keys.wrapped([ann])
    assert keys.on_disk(wrapped)
    assert keys.shred([ann]) == 1
    assert not keys.on_disk(wrapped)
    with pytest.raises(KeyShredded):
        keys.key(ann)
    assert keys.key(ben)
    assert keys.indexes([ann]) == []
