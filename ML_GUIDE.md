# Reading Pulse's latency detectors

Start with one website. A successful 150 ms response and a 503 that took 600 ms both have measured latencies. A timeout has no latency value, so it affects uptime and incidents but stays out of the model. The model answers “Was this measurement unusual for this site?” Availability is a separate question.

## From PostgreSQL to a vector

The [anomaly endpoint](api.py) selects a page of URLs. For each URL, a lateral join runs a small query for its latest 300 timed checks. The outer query orders them from oldest to newest. Python groups the rows by URL and calls [analyze](detection.py#L23) once per group. A separate model for each site prevents one site's normal speed from becoming another site's alarm threshold.

Each sample contributes one feature, response time in milliseconds. Timestamps determine order. The input is a one-dimensional NumPy array. The timestamps, status labels and other sites' values are never training features.

## detection.py, line by line

| Line | What Python does and why                                                                                                                                                               |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | Import NumPy as `np` for array operations.                                                                                                                                             |
| 2    | Import scikit-learn's Isolation Forest estimator.                                                                                                                                      |
| 4    | Set a minimum of 30 older observations. This is an engineering choice, not a statistical guarantee.                                                                                    |
| 5    | Use the preceding 20 observations for rolling statistics. This counts samples, so a scheduling gap changes the wall-clock duration.                                                    |
| 8    | Define a function with separate arrays for training and scoring.                                                                                                                       |
| 9    | Create a forest. Seed 42 makes the random splits reproducible. Automatic contamination uses the library's default decision threshold without imposing a fixed percentage of anomalies. |
| 10   | Reshape into rows with one feature column. The -1 asks NumPy to infer the row count. Fit learns splits using only the older data.                                                      |
| 11   | Predict on newer points. Comparing the predictions with -1 gives a Boolean array, one flag per point.                                                                                  |
| 14   | Define a rolling calculation for the point at position i.                                                                                                                              |
| 15   | Slice from the larger of zero and i minus 20 to just before i. The observation being judged cannot change its own threshold.                                                           |
| 16   | Compute the arithmetic mean and population standard deviation. Convert NumPy scalars to Python floats for JSON.                                                                        |
| 19   | Define the statistical comparison used by the API and evaluation.                                                                                                                      |
| 20   | Flag a point strictly farther than three standard deviations from the mean in either direction. When the spread is zero, any change is flagged.                                        |
| 23   | Begin the per-site calculation.                                                                                                                                                        |
| 24   | A list comprehension extracts response times in chronological order and NumPy builds the vector.                                                                                       |
| 25   | Store the URL, available sample count and required total of 31.                                                                                                                        |
| 26   | Start with zero fitted samples, readiness false and no scored points.                                                                                                                  |
| 27   | Check whether at most 30 observations are available.                                                                                                                                   |
| 28   | Return early because the model still needs an observation outside the training set.                                                                                                    |
| 30   | Choose the split as the larger of 30 and the total minus 50. With 40 samples, train on 30 and score 10. With 300, train on 250 and score 50.                                           |
| 31   | Record how many observations actually trained the model and mark it ready.                                                                                                             |
| 32   | Slice the array into non-overlapping training and evaluation periods. Fit once for this request.                                                                                       |
| 33   | Enumerate the flags starting at the split index to align them with the original rows.                                                                                                  |
| 34   | Recompute the rolling statistics for each scored point. Earlier scored observations can enter this window. The forest stays fixed for the batch.                                       |
| 35   | Append a dictionary for the chart.                                                                                                                                                     |
| 36   | Unpack the original sample with ** and include the rolling values and forest flag.                                                                                                     |
| 37   | Add the independent three-sigma decision.                                                                                                                                              |
| 38   | Close the dictionary and append calls.                                                                                                                                                 |
| 39   | Return the model summary and its scored observations.                                                                                                                                  |

## The math behind a marker

For n previous latencies, the mean is the sum divided by n. The population standard deviation is the square root of the average squared distance from the mean.

$$
\mu = \frac{1}{n}\sum_{i=1}^{n} x_i, \qquad
\sigma = \sqrt{\frac{1}{n}\sum_{i=1}^{n}(x_i-\mu)^2}
$$

For a worked example, suppose ten previous values are 90 ms and ten are 110 ms. The mean is 100 ms, the variance is 100 ms² and the standard deviation is 10 ms. The strict test |x − 100| > 30 flags 131 ms but accepts 130 ms. Outliers can inflate the spread and hide later spikes. Real latencies can be skewed, so a three-sigma threshold does not promise any particular false-positive rate.

Isolation Forest repeatedly chooses random cut points between feature values. A point far from the cluster often ends up alone after only a few cuts. Averaging path lengths across many trees reduces the effect of a single lucky cut. The original isolation score is approximately 2 raised to the power −E[h(x)] / c(n), where E[h(x)] is average path length and c(n) normalizes for the tree sample size. Shorter paths give larger isolation scores. Scikit-learn uses the opposite score direction internally and exposes the -1 label for outliers. Pulse consumes that label. A flag is neither a probability nor evidence of an outage.

The overview matches flags to measurements by URL and timestamp. Red marks forest-only flags, blue marks statistical-only flags and gold marks agreement. The anomaly view shows the rolling mean as a dashed line. Time filters crop the displayed points after training, so a short display window keeps its historical context.

## evaluate.py, line by line

Run `python evaluate.py` and `python -m pytest -q test_operations.py -k reproducible` in the virtual environment. This experiment never writes to PostgreSQL.

| Line | Meaning                                                                                                  |
| ---- | -------------------------------------------------------------------------------------------------------- |
| 1    | Describe the controlled experiment.                                                                      |
| 2    | Import NumPy for data generation.                                                                        |
| 3    | Import the classification metrics helper.                                                                |
| 5    | Reuse the live implementations for both detectors.                                                       |
| 8    | Define a repeatable experiment.                                                                          |
| 9    | Start the seeded random generator.                                                                       |
| 10   | Draw 300 observations from a normal distribution with mean 200 and standard deviation 20 ms.             |
| 11   | Initialize the 50 test labels to false.                                                                  |
| 12   | Mark five specified zero-based positions as injected anomalies.                                          |
| 13   | Add 150 ms only at those positions. Multiplication treats true as 1 and false as 0.                      |
| 14   | Create an empty list of baseline decisions.                                                              |
| 15   | Iterate over indices 250 through 299.                                                                    |
| 16   | Compute the prior window for this index.                                                                 |
| 17   | Store the statistical decision.                                                                          |
| 19   | Create the returned metrics dictionary.                                                                  |
| 20   | Iterate over detector names and predictions.                                                             |
| 21   | Fit on the first 250 observations and score the final 50.                                                |
| 22   | Pair the statistical detector with the decisions computed above.                                         |
| 23   | End the list and enter the loop body.                                                                    |
| 24   | Unpack precision, recall and F1. The unused fourth result is assigned to an underscore.                  |
| 25   | Compare predictions to injected labels with true as the positive class. Use zero for an undefined ratio. |
| 26   | Finish the metric call.                                                                                  |
| 27   | Store full precision values for tests.                                                                   |
| 28   | Print each metric rounded to three decimal places.                                                       |
| 29   | Return both sets of metrics.                                                                             |
| 32   | Check whether this file was run directly.                                                                |
| 33   | Launch the experiment. Imports alone do not launch it.                                                   |

Precision = correct flags / all flags. Recall = correct flags / injected spikes. F1 = 2 × precision × recall / (precision + recall). In this seeded experiment the forest found 5 of 5 with 10 false positives, while the rolling rule found 4 of 5 with zero false positives. The test checks those ratios twice. This is one simulated distribution. Production has no labeled ground truth, so Pulse reports no live accuracy. Neither detector sends incident emails. Those depend on consecutive DOWN checks.
