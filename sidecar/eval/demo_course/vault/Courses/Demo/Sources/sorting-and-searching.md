---
doc_id: f419b403d2db76bbd6fb20ec9e0382f44e7c45ffa608d2b8548b047798d3a00a
title: "sorting-and-searching"
source_file: "sorting-and-searching.pdf"
pages: 3
parser: "cockpit-fast 0.1.4"
ingested_at: 2026-01-01T00:00:00+00:00
---

## Sorting and Searching

Binary search

Binary search finds a value in a sorted array. It compares the target with the middle element and discards the half that cannot contain the target. Each step halves the remaining range, so the running time is O(log n). For one million sorted items, about 20 comparisons are enough.

Binary search needs random access and a sorted array. On an unsorted array, or on a linked list, the algorithm loses its advantage, and linear search with O(n) time is the usual choice.

Merge sort splits the array into two halves. It sorts each half by recursion. Then it merges the two sorted halves. Merge sort always needs O(n log n) time. It needs O(n) extra memory for merging. Merge sort is stable: equal keys keep their order.

### Complexity and hash tables

The table compares common sorting algorithms.

Algorithm

Best case

Average case

Worst case

Insertion sort

O(n)

O(n^2)

O(n^2)

Quicksort

O(n log n)

O(n log n)

O(n^2)

Merge sort

O(n log n)

O(n log n)

O(n log n)

Heapsort

O(n log n)

O(n log n)

O(n log n)

A hash table stores key and value pairs. A hash function turns each key into an array index, so lookup takes O(1) time on average. Two keys can land on the same index, which is called a collision. Two usual remedies are chaining, where each slot holds a list, and open addressing, where the table probes for another free slot.
