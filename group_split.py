"""Non-destructive multi-boundary split of a scan scene."""
from language import translate as _tr
import copy
import math
import bisect
import engine as E


def split_group(p, index, cuts):
    """Return a new project and report; cuts are 1-based 'after photo' indices."""
    s=p['scenes'][index]; n=len(s['photos'])
    if s['mode']!=E.MODES[0] or n<2:
        raise ValueError(_tr('2枚以上のスキャングループを選択してください。', 'Select a scan group with at least two photos.'))
    cuts=sorted(set(cuts))
    if not cuts or any(not isinstance(k,int) or not 0<k<n for k in cuts):
        raise ValueError(_tr('有効な分割位置を1つ以上選択してください。', 'Select at least one valid split position.'))
    W,outw,widths=E.scan_geometry(s,p); gap=p['gap']; F=p['fps']
    axis = int(E.vertical(s))
    coord = 'cy' if axis else 'cx'
    starts=[0]
    for w in widths: starts.append(starts[-1]+w+gap)
    bounds=[0]+cuts+[n]; parts=[]; spans=[]
    for a,b in zip(bounds,bounds[1:]):
        lo=starts[a]; hi=starts[b]-gap
        t=copy.deepcopy(s)
        t.update(name=f'{s["name"]} ({a+1}–{b})',photos=copy.deepcopy(s['photos'][a:b]),group_captions=[],pauses=[],head=0.,tail=0.,transition=_tr('なし', 'None'),transition_sec=0.)
        parts.append(t);spans.append((lo,hi))
    kept=0; dropped=[]
    for c in s.get('group_captions',[]):
        # Match engine.caption's actual pixel placement, including outline and italic.
        cx=W*c[coord]; layer=E.caption_layer(dict(c,visible=True))
        if layer is not None and layer.getbbox():
            left=round(cx-layer.size[axis]/2); bbox=layer.getbbox(); x0=left+bbox[axis]; x1=left+bbox[axis+2]
            # Preserve original clipping at the outside of the full group.
            x0=max(0,x0);x1=min(W,x1)
            owner=next((j for j,(lo,hi) in enumerate(spans) if lo<=x0<x1<=hi),None)
        else:
            owner=next((j for j,(lo,hi) in enumerate(spans) if lo<=cx<hi or (j==len(spans)-1 and cx==hi)),None)
        if owner is None:
            dropped.append(c.get('caption',''));continue
        lo,hi=spans[owner]; q=copy.deepcopy(c);q[coord]=((left+layer.size[axis]/2 if layer is not None and layer.getbbox() else cx)-lo)/(hi-lo)
        parts[owner]['group_captions'].append(q);kept+=1
    olddist=max(0,W-outw)
    for a in s['pauses']:
        q=copy.deepcopy(a)
        if 'photo' in a:
            k=int(a['photo']); j=bisect.bisect_right(bounds,k)-1
            if not 0<=k<n:continue
            q['photo']=k-bounds[j]
        elif 'pos' in a:
            center=(a['pos']*olddist+outw/2) if olddist else W/2
            j=min(range(len(spans)),key=lambda i:max(spans[i][0]-center,center-spans[i][1],0))
            lo,hi=spans[j]; dist=max(0,hi-lo-outw)
            q['pos']=min(1,max(0,(center-lo-outw/2)/dist)) if dist else 0.
        else:continue
        parts[j]['pauses'].append(q)
    if s['direction'] in E.SCAN_DIRECTIONS[1::2]:parts.reverse()
    parts[0]['head']=s['head'];parts[-1]['tail']=s['tail']
    parts[0]['transition']=s['transition'];parts[0]['transition_sec']=s['transition_sec']
    if s['fixed']:
        # Preserve the exact original number of frames. Internal transitions are cuts.
        def overlap(t):return round(t['transition_sec']*F) if t['transition'] not in (_tr('なし', 'None'),_tr('スイッチ', 'Cut')) else 0
        left=overlap(s) if index else 0
        right=overlap(p['scenes'][index+1]) if index+1<len(p['scenes']) else 0
        mins=[]; weights=[]
        for i,t in enumerate(parts):
            still = E.hold_frames(t,F)
            mins.append(max(still+2,(left if i==0 else 0)+(right if i==len(parts)-1 else 0)+1))
            weights.append(1 if E.stationary(t) else (max(0,E.scan_geometry(t,p)[0]-outw) or outw*.15))
        total=round(s['seconds']*F); remain=total-sum(mins)
        if remain<0:raise ValueError(_tr('分割後の固定時間が不足します。固定秒数を増やすか、時間固定を解除してから分割してください。', 'Increase the fixed duration or unlock it before splitting.'))
        shares=[remain*w/sum(weights) for w in weights]; counts=[int(v) for v in shares]
        for i in sorted(range(len(parts)),key=lambda i:shares[i]-counts[i],reverse=True)[:remain-sum(counts)]:counts[i]+=1
        for t,m,c in zip(parts,mins,counts):t['seconds']=(m+c)/F
    result=copy.deepcopy(p);result['scenes'][index:index+1]=parts
    # Do not turn a playable project into an invalid one without warning.
    try:E.plan(p)
    except ValueError:pass
    else:
        try:E.plan(result)
        except ValueError as exc:raise ValueError(f"{_tr('分割後の時間配分が不足します。停止時間や固定時間を調整してください。\n', 'Adjust holds or fixed durations before splitting.\n')}{exc}") from exc
    return result, {'groups':len(parts),'kept':kept,'dropped':dropped,'photo_captions':sum(bool(a.get('caption'))+len(a.get('extra_captions',[])) for a in s['photos'])}
