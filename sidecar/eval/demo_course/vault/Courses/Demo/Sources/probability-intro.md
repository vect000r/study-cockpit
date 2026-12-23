---
doc_id: b5c871c294b1e7662eb5695bd6258d177b188ed3e44da994e8f7ce4e1a01120b
title: "probability-intro"
source_file: "probability-intro.pdf"
pages: 3
parser: "cockpit-fast 0.1.4"
ingested_at: 2026-01-01T00:00:00+00:00
---

## Introduction to Probability

Events and probability

Probability measures how likely an event is. A sample space is the set of all possible outcomes of an experiment, and an event is any subset of the sample space. The probability of an event is a number between 0 and 1, where 0 means the event is impossible and 1 means it is certain.

Every probability model obeys three axioms. First, the probability of any event is not negative. Second, the probability of the whole sample space equals 1. Third, for events that cannot happen together, the probability of their union is the sum of their probabilities.

Three rules follow from the axioms:

- The complement rule: the probability that an event does not happen is 1 minus the probability that it happens.

- The addition rule: P(A or B) = P(A) + P(B) - P(A and B).

- Independence: two events are independent when P(A and B) = P(A) P(B).

Fair dice show the rules at work. The chance of rolling a six is 1/6, so the chance of not rolling a six is 5/6.

### Conditional probability and Bayes' theorem

The conditional probability of A given B is the probability that A happens when we already know that B happened. It is defined as P(A | B) = P(A and B) / P(B), and it only makes sense when P(B) is greater than 0.

Bayes' theorem reverses the direction of a conditional probability:

P(A | B) = P(B | A) P(A) / P(B)

A standard example is a medical test. Suppose 1 percent of people have a disease, the test finds the disease in 90 percent of sick people, and it wrongly reports the disease in 5 percent of healthy people. A person with a positive test is sick with probability 0.009 / (0.009 + 0.0495), which is about 15 percent. The result looks surprising because the disease is rare, so most positive tests come from healthy people.

The total probability law supports this calculation: P(B) is the sum of P(B | A) P(A) over all the ways A can occur.

Random variables and common distributions

A random variable assigns a number to every outcome of an experiment. Its expected value is the average result over many repetitions, weighted by probability. Its variance measures how far the results typically spread around the expected value, and the standard deviation is the square root of the variance.

The table lists four common distributions.

Distribution

Describes

Expected value

Variance

Bernoulli(p)

one yes or no trial

p

p(1 - p)

Binomial(n, p)

successes in n trials

np

np(1 - p)

Poisson(lambda)

events in a fixed

lambda

lambda interval

Uniform(a, b)

equal chance on an

(a + b) / 2

(b - a)^2 / 12 interval

The law of large numbers states that the average of many independent repetitions gets closer to the expected value as the number of repetitions grows.
