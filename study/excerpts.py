"""Bounded, contiguous source windows around useful literal or term matches."""

import re

MAX_WINDOW = 800
MAX_EXCERPT_CHARACTERS = 2400
MAX_EXCERPTS = 12


def _best_group(hits,width):
    """Linear sliding window: distinct terms, then compactness, then source order."""
    hits=[h for h in hits if h[1]-h[0]<=width]
    counts={};left=0;best=None
    for right,(start,end,term) in enumerate(hits):
        counts[term]=counts.get(term,0)+1
        while left<=right and (end-hits[left][0]>width or counts[hits[left][2]]>1):
            old=hits[left][2];counts[old]-=1
            if not counts[old]:del counts[old]
            left+=1
        if left<=right:
            first=hits[left][0];score=(len(counts),-(end-first),-first)
            if best is None or score>best[0]:best=(score,first,end)
    return best


def source_windows(text,query,mode):
    """Return separate exact ranges; context is never joined under one citation."""
    if mode=='literal':
        first=text.find(query)
        if first<0:return []
        width=min(MAX_WINDOW,len(text));start=max(0,min(first-100,len(text)-width))
        return [(start,start+width)]
    terms={t.casefold() for t in query.split()}
    hits=[(m.start(),m.end(),m.group().casefold()) for m in re.finditer(r'\w+',text) if m.group().casefold() in terms]
    if not hits:return [(0,min(MAX_WINDOW,len(text)))] if text else []
    remaining={h[2] for h in hits};windows=[];budget=MAX_EXCERPT_CHARACTERS
    while remaining and budget and len(windows)<MAX_EXCERPTS:
        pending=[h for h in hits if h[2] in remaining]
        lengths={term:min(end-start for start,end,t in pending if t==term) for term in remaining}
        # Reserve enough code points to show each remaining term.
        capacity=min(MAX_WINDOW,budget-sum(lengths.values())+min(lengths.values()))
        if capacity<=0:break
        width=min(capacity,len(text));best=_best_group(pending,width)
        if best is None:break
        _,first,last=best
        start=max(0,min(first-100,len(text)-width))
        start=max(start,last-width);end=start+width
        windows.append((start,end));budget-=width
        remaining-={term for a,b,term in hits if start<=a and b<=end}
    # Primary excerpt is the best cluster. Secondary excerpts follow source order.
    return windows[:1]+sorted(windows[1:])
