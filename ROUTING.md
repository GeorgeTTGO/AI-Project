# Exploratory routing experiment

Added after the base results, while the extra API job was running. This analysis is outside the three planned tests. It reuses existing model decisions, requires no training or new data and gives no credit for abstaining. It compares deployment policies under uniform random selection of distinct judges. There is no retrospective selection of the best route.

For every question and both starting orders, enumerate the 24 permutations of three distinct judges from four. Average routes within question. Keep the same permutation when reversing order and changing a candidate. Each route is a simulated deployment. Enumerating permutations increases neither the number of independent observations nor the number of paid calls.

* **Direct** uses judge i in the starting order.
* **SwapPeer** asks i in both orders. Keep agreement. Otherwise ask j in the starting order. This uses exactly the same number of calls as the checklist on the same initial judgments.
* **PeerSame** asks i and j in the starting order. Keep agreement. Otherwise ask k in the starting order.
* **PeerSwap** changes only the order for j in PeerSame. The difference from PeerSame separates order balancing from model diversity.

All choices use mapped identities, including ties. On conflict the third judge decides. No judge sees other votes. Calls and tokens count only the decisions a deployed system would request. Compute the fraction of direct errors where the two initial votes agree (unreachable errors), fixes and newly introduced errors. Compare both archived and fresh reference-free runs on 60 human questions. On the fresh run also compute agreement with the constructed answer and fixed-order SS-to-SV and SS-to-VS change rates for the 30 factual questions. Use question-level paired intervals. Both rounds share questions. A route that improves the average may still underperform an individual judge.
