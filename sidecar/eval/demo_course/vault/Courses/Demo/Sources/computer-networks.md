---
doc_id: d4abd5b32bbd876bd7de76fad34d18dd1b84494950c6228c80913bf193ecbc3a
title: "computer-networks"
source_file: "computer-networks.pdf"
pages: 3
parser: "cockpit-fast 0.1.4"
ingested_at: 2026-01-01T00:00:00+00:00
---

## Computer Networks in Brief

### The layered model

A network protocol stack splits communication into layers. Each layer offers a service to the layer above and uses the service of the layer below. The TCP/IP model has four layers.

Layer

Task

Example protocols

Application

talks to the user program

HTTP, DNS, SMTP

Transport

delivers data between programs TCP, UDP

Internet

routes packets between

IP, ICMP networks

Link

sends frames over one physical

Ethernet, Wi-Fi link

Layering lets engineers replace one layer without changing the others. A web browser does not need to know whether the data travels over Wi-Fi or over a cable.

### TCP and UDP

TCP is a reliable transport protocol. It opens a connection with a three-way handshake: the client sends SYN, the server answers with SYN-ACK, and the client confirms with ACK. After that, TCP numbers every byte, retransmits lost segments and slows down when the network is congested.

UDP is a simple transport protocol without connections. It sends independent datagrams and never retransmits them. The choice depends on the application:

- Use TCP for web pages, email and file transfer, where every byte must arrive.

- Use UDP for voice calls, games and DNS queries, where a late packet is worse than a lost one.

Port numbers identify the program on a host, for example port 443 for HTTPS and port 53 for DNS.

### Latency and throughput

Latency is the time a single packet needs to travel from sender to receiver. Throughput, also called bandwidth in everyday speech, is the amount of data delivered per second. A satellite link can have high throughput and still feel slow because of its large latency.

The time to transfer a file can be estimated with a simple formula:

transfer time = latency + file size / bandwidth

Total delay on a path has four parts: processing delay in routers, queueing delay while packets wait in a buffer, transmission delay to push the bits onto the link, and propagation delay for the signal to cross the distance. When a router buffer fills up, new packets are dropped. TCP treats this packet loss as a sign of congestion and reduces its sending rate.
