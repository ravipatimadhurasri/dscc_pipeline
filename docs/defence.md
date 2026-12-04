# Oral defence

Use ten minutes for the presentation and reserve five minutes for questions.

1. **Model and API, 2 minutes.** Explain the four measurements, held-out split, baseline and macro F1. Describe the difference between model latency and end-to-end delay.
2. **Live pipeline, 3 minutes.** Upload a uniquely named JSON file. Follow its name into the dashboard. Show the invalid input reason and poison evidence. Explain why the ETag and conditional create matter on retries.
3. **Infrastructure and release, 3 minutes.** Trace the diagram. Explain managed identities, the storage fallback, GitHub's production reviewer and SHA-tagged deployments.
4. **Operations and costs, 2 minutes.** Show the fired alert, the five worker failures, scale-to-zero and the interim tagged cost. Explain how to complete the D15 comparison and post-defence cleanup.

Each member should present work they actually did and prepare to explain another part. Suggested questions: What if Event Grid duplicates an event? What if the API is cold? Why do the prediction and end-to-end latencies differ? Who can deploy? How can the team prove that a resource has stopped costing money?
