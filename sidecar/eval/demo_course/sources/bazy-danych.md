# Podstawy baz danych

## Model relacyjny

Baza relacyjna przechowuje dane w tabelach. Tabela składa się z wierszy, zwanych krotkami, i kolumn, zwanych atrybutami. Każdy wiersz opisuje jeden obiekt, na przykład jednego studenta lub jeden kurs.

Klucz główny jednoznacznie identyfikuje wiersz w tabeli i nie może się powtarzać ani być pusty. Klucz obcy to kolumna, która wskazuje na klucz główny innej tabeli i w ten sposób łączy dwie tabele. System bazy danych pilnuje spójności: nie pozwoli dodać oceny dla nieistniejącego studenta.

Dobrze zaprojektowana tabela ma jasny cel. Dane o studentach i dane o ocenach trzymamy w osobnych tabelach i łączymy je kluczem obcym.

\pagebreak

## Język SQL

SQL to język zapytań do baz relacyjnych. Najważniejsze polecenia to:

- SELECT wybiera kolumny z tabeli.
- WHERE filtruje wiersze według warunku.
- JOIN łączy wiersze z dwóch tabel na podstawie klucza.
- GROUP BY grupuje wiersze, a funkcje COUNT, SUM i AVG liczą wyniki dla każdej grupy.
- ORDER BY sortuje wynik.

Przykład zapytania: SELECT kurs, AVG(ocena) FROM oceny GROUP BY kurs ORDER BY kurs. Zapytanie zwraca średnią ocenę dla każdego kursu. Polecenie INSERT dodaje wiersze, UPDATE zmienia je, a DELETE usuwa.

Transakcja to grupa operacji wykonywanych jak jedna całość: albo wszystkie się udają, albo żadna. Dzięki temu przelew pieniędzy nie zgubi środków, gdy awaria nastąpi w połowie operacji.

\pagebreak

## Normalizacja i indeksy

Normalizacja usuwa powtórzenia danych i chroni przed błędami przy zmianach. Kolejne postacie normalne opisuje tabela.

| Postać | Warunek |
| 1NF | każda komórka zawiera jedną wartość |
| 2NF | każdy atrybut zależy od całego klucza |
| 3NF | atrybuty nie zależą od innych atrybutów niekluczowych |

Indeks przyspiesza wyszukiwanie, podobnie jak skorowidz w książce. Najczęściej używa się B-drzewa, które znajduje wiersz w czasie logarytmicznym. Koszt indeksu to dodatkowe miejsce na dysku i wolniejsze zapisy, bo przy każdej zmianie system musi uaktualnić także indeks.
