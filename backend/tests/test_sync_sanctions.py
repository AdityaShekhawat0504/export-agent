from app.sync_sanctions import parse_eu, parse_ofac


def test_ofac_keeps_names_and_aliases_but_not_ships():
    sdn = '1,"MAHAN AIR",-0- ,"X"\r\n2,"OCEAN STAR","vessel","X"\r\n\x1a'
    alt = '1,10,"aka","MAHAN AIRLINES",-0- \r\n2,11,"aka","SEA STAR",-0- \r\n\x1a'
    assert parse_ofac(sdn, alt) == {"MAHAN AIR", "MAHAN AIRLINES"}


def test_eu_reads_the_whole_name_column():
    text = 'Entity_LogicalId;NameAlias_WholeName\n1;Рособоронэкспорт\n1;""\n'
    assert parse_eu(text) == {"Рособоронэкспорт"}
