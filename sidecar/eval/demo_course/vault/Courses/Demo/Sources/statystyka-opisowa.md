---
doc_id: e2e274ac76e38dee40c5ce2cf92601af27f23ab379f9b5bf427b8537ca33ac16
title: "statystyka-opisowa"
source_file: "statystyka-opisowa.pdf"
pages: 3
parser: "cockpit-fast 0.1.4"
ingested_at: 2026-01-01T00:00:00+00:00
---

## Statystyka opisowa

### Miary położenia

Statystyka opisowa streszcza zbiór liczb za pomocą kilku wartości. Miary położenia mówią, wokół jakiej wartości skupiają się dane.

Średnia arytmetyczna to suma wszystkich wartości podzielona przez ich liczbę:

średnia = (x1 + x2 + ... + xn) / n

Mediana to wartość środkowa po uporządkowaniu danych. Gdy liczba obserwacji jest parzysta, mediana jest średnią dwóch środkowych wartości. Moda to wartość, która występuje najczęściej.

Mediana jest odporna na wartości odstające. Jeśli w grupie pięciu pensji jedna jest bardzo wysoka, średnia mocno wzrośnie, a mediana prawie się nie zmieni.

### Miary rozproszenia

Miary rozproszenia opisują, jak bardzo wyniki różnią się od siebie. Rozstęp to różnica między największą a najmniejszą wartością. Wariancja to średni kwadrat odchylenia od średniej, a odchylenie standardowe to pierwiastek z wariancji.

wariancja = suma (xi - średnia)^2 / n

Przykładowe wyniki trzech grup studentów w kolokwium pokazuje tabela.

Grupa

Średnia

Odchylenie standardowe

A

B

C

Grupy A i B mają tę samą średnią, ale w grupie B wyniki są znacznie bardziej rozproszone. Samo porównanie średnich ukrywa tę różnicę.

### Wykresy i korelacja

Wybór wykresu zależy od rodzaju danych:

- Histogram pokazuje rozkład jednej zmiennej liczbowej.

- Wykres pudełkowy pokazuje medianę, kwartyle i wartości odstające.

- Wykres rozrzutu pokazuje związek między dwiema zmiennymi.

Współczynnik korelacji Pearsona mierzy siłę liniowego związku dwóch zmiennych. Przyjmuje wartości od -1 do 1. Wartość bliska 1 oznacza silny związek dodatni, wartość bliska -1 silny związek ujemny, a wartość bliska 0 brak związku liniowego. Korelacja nie dowodzi przyczynowości: dwie zmienne mogą rosnąć razem z powodu trzeciego czynnika.
