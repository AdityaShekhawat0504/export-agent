import pytest

from app import sync_sanctions
from app.core.config import settings
from app.sync_sanctions import parse_eu, parse_ofac


def test_ofac_keeps_names_and_aliases_but_not_ships():
    sdn = '1,"MAHAN AIR",-0- ,"X"\r\n2,"OCEAN STAR","vessel","X"\r\n\x1a'
    alt = '1,10,"aka","MAHAN AIRLINES",-0- \r\n2,11,"aka","SEA STAR",-0- \r\n\x1a'
    assert parse_ofac(sdn_csv=sdn, alt_csv=alt) == {"MAHAN AIR", "MAHAN AIRLINES"}


def test_eu_reads_the_whole_name_column_and_the_file_date():
    text = (
        'fileGenerationDate;NameAlias_WholeName\n16/12/2026;Рособоронэкспорт\n16/12/2026;""\n'
    )
    assert parse_eu(text) == ({"Рособоронэкспорт"}, "16/12/2026")


def test_truncated_download_keeps_the_old_list(monkeypatch):
    class Response:
        text = "fileGenerationDate;NameAlias_WholeName\n"
        headers = {}

        def raise_for_status(self):
            pass

    monkeypatch.setattr(sync_sanctions.httpx.Client, "get", lambda self, url: Response())
    before = settings.sanctions_file.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="keeping the old list"):
        sync_sanctions.main()
    assert settings.sanctions_file.read_text(encoding="utf-8") == before
