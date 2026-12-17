"""Score only the papers you held out.

Corrective RAG is not "it felt better". A correction counts when the held-out score
moves, and a run that scores a practice set is not a smaller result -- it is an invalid
one, because the tutor has been developed against those papers all along.
"""
