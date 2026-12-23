---
doc_id: b266567edff6d45d6b9b335d2f2737bb9e6e07f43a07519d26d6b636083f665c
title: "systemy-operacyjne"
source_file: "systemy-operacyjne.pdf"
pages: 3
parser: "cockpit-fast 0.1.4"
ingested_at: 2026-01-01T00:00:00+00:00
---

## Systemy operacyjne

### Procesy i wątki

System operacyjny zarządza zasobami komputera i uruchamia programy. Proces to uruchomiony program wraz z własną pamięcią i zasobami. Wątek to jednostka wykonania wewnątrz procesu. Wątki jednego procesu dzielą pamięć, więc łatwo wymieniają dane, ale muszą uważać na jednoczesne zmiany.

Proces może być w jednym z trzech stanów:

- nowy lub gotowy, gdy czeka na procesor,

- działający, gdy wykonuje instrukcje,

- oczekujący, gdy czeka na dysk lub sieć.

Przełączenie kontekstu to zapisanie stanu jednego procesu i wczytanie stanu innego. Kosztuje czas, dlatego system nie przełącza procesów zbyt często.

### Planowanie procesora

Planista decyduje, który gotowy proces dostanie procesor. Najprostsze algorytmy to FCFS, czyli kolejka w kolejności zgłoszeń, oraz SJF, który wybiera najkrótsze zadanie. Round Robin daje każdemu procesowi kwant czasu, na przykład 10 ms, i po jego upływie odsyła proces na koniec kolejki.

Algorytm

Zaleta

Wada

FCFS

prosty i sprawiedliwy

krótkie zadania czekają za długimi

SJF

najmniejszy średni czas

wymaga znajomości długości oczekiwania

zadań

Round Robin

dobry czas odpowiedzi

duży koszt przy małym kwancie

Zbyt mały kwant sprawia, że system traci czas głównie na przełączanie kontekstu. Zbyt duży kwant zamienia Round Robin w FCFS.

### Pamięć wirtualna

Pamięć wirtualna daje każdemu procesowi wrażenie własnej, dużej przestrzeni adresowej. System dzieli pamięć na strony o stałym rozmiarze, zwykle 4 KB. Tablica stron przekłada adresy wirtualne na fizyczne.

Gdy proces sięga po stronę, której nie ma w pamięci operacyjnej, następuje błąd strony. System wczytuje brakującą stronę z dysku i, jeśli pamięć jest pełna, usuwa inną stronę. Algorytm LRU usuwa stronę, której nie używano najdłużej.

Gdy procesy nieustannie wymieniają strony między pamięcią a dyskiem, system poświęca niemal cały czas na obsługę błędów stron. To zjawisko nazywa się szamotaniem.
