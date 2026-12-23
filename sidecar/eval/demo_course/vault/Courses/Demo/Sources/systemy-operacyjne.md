---
doc_id: 66240a0c8785b3ab5b2f224822915ee884e210d5afc9f04f1f88c0e3260d2ef8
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

Pamięć wirtualna daje każdemu procesowi własną przestrzeń adresową. System dzieli pamięć na strony o stałym rozmiarze, zwykle 4 KB. Tablica stron przekłada adresy wirtualne na fizyczne. Gdy brakuje strony w pamięci, następuje błąd strony. System wczytuje wtedy stronę z dysku. Algorytm LRU usuwa stronę, której nie używano najdłużej. Gdy procesy ciągle wymieniają strony z dyskiem, następuje szamotanie.
