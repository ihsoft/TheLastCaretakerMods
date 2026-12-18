"""Execution-only card avoidance; mirrored in graph_layout.js. Coordinates are SVG units."""
from heapq import heappush, heappop
from itertools import count
import re

CLEARANCE = 14
STUB = 24
BEND_COST = 18
TRACK_GAP = 12


def break_edges(nodes, edges):
    """Only the known stock macro's Break input is an exit, not body re-entry."""
    macros = set()
    for node in nodes:
        reference = node.get('properties', {}).get('MacroGraphReference', '')
        graph = re.search(r'(?:^|[, (])MacroGraph="([^"]+)"', reference)
        if (node.get('kind') == 'MacroInstance' and graph and graph[1] ==
                "/Script/Engine.EdGraph'/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForLoopWithBreak'"
                and {'in:Execute', 'in:Break', 'out:LoopBody', 'out:Completed'} <= node.get('pins', {}).keys()):
            macros.add(node['id'])
    return {i for i, (_, _, target, pin, execution) in enumerate(edges)
            if execution and target in macros and pin == 'Break'}


def feedback_lanes(nodes, edges, exits=()):
    """Identify actual execution-cycle returns, independent of wrapping/direction."""
    adjacent = {n: [] for n in nodes}
    incoming = {n: 0 for n in nodes}
    for index, (source, _, target, _, execution) in enumerate(edges):
        if execution and index not in exits:
            adjacent[source].append((index, target))
            incoming[target] += 1
    state, returns = {}, set()
    for root in sorted(nodes, key=lambda n: (incoming[n] != 0, n)):
        if root in state:
            continue
        state[root] = 1
        stack = [(root, iter(adjacent[root]))]
        while stack:
            node, links = stack[-1]
            edge = next(links, None)
            if edge is None:
                state[node] = 2
                stack.pop()
                continue
            index, target = edge
            if state.get(target) == 1:
                returns.add(index)
            elif target not in state:
                state[target] = 1
                stack.append((target, iter(adjacent[target])))
    return {index: lane for lane, index in enumerate(sorted(returns))}


def feedback_label(start, end, boxes, horizontal, lane):
    if horizontal:
        outside = max(y+h for x, y, w, h in boxes.values()) + 48 + 24*lane
        return ((start[0]+end[0])/2, outside-8)
    outside = max(x+w for x, y, w, h in boxes.values()) + 48 + 24*lane
    return (outside+10, (start[1]+end[1])/2)


def segment_clear(a, b, rects):
    if a[0] == b[0]:
        return not any(l < a[0] < r and max(min(a[1], b[1]), t) < min(max(a[1], b[1]), d)
                       for l, t, r, d in rects)
    return not any(t < a[1] < d and max(min(a[0], b[0]), l) < min(max(a[0], b[0]), r)
                   for l, t, r, d in rects)


def curve_hits(points, rect):
    """Conservative adaptive Bezier/rectangle interior test."""
    l, t, r, b = rect
    xs, ys = zip(*points)
    if max(xs) <= l or min(xs) >= r or max(ys) <= t or min(ys) >= b:
        return False
    if max(max(xs)-min(xs), max(ys)-min(ys)) < .5:
        return True
    a, b, c, d = points
    mid = lambda p, q: ((p[0]+q[0])/2, (p[1]+q[1])/2)
    ab, bc, cd = mid(a, b), mid(b, c), mid(c, d)
    abc, bcd = mid(ab, bc), mid(bc, cd)
    center = mid(abc, bcd)
    return curve_hits((a, ab, abc, center), rect) or curve_hits((center, bcd, cd, d), rect)


def simplify(points):
    result = []
    for point in points:
        if result and point == result[-1]:
            continue
        while len(result) >= 2 and ((result[-2][0] == result[-1][0] == point[0]) or
                                    (result[-2][1] == result[-1][1] == point[1])):
            result.pop()
        result.append(point)
    return result


def tracks_clear(a, b, tracks, destination=None, merge=None):
    """Crossing is allowed; parallel runs must be separate outside a real join."""
    if a[0] != b[0] and a[1] != b[1]:
        return True  # Short, divergent fan-out at one shared source port.
    axis = 0 if a[0] == b[0] else 1
    along = 1-axis
    for c, d, other in tracks:
        if c[axis] != d[axis] or abs(a[axis]-c[axis]) >= TRACK_GAP-1e-7:
            continue
        lo = max(min(a[along], b[along]), min(c[along], d[along]))
        hi = min(max(a[along], b[along]), max(c[along], d[along]))
        if hi-lo <= 1e-7:
            continue
        if (merge and other == destination and abs(a[axis]-c[axis]) < 1e-7
                and abs(a[axis]-merge[0][axis]) < 1e-7
                and abs(merge[0][axis]-merge[1][axis]) < 1e-7
                and lo >= min(merge[0][along], merge[1][along])-1e-7
                and hi <= max(merge[0][along], merge[1][along])+1e-7):
            continue
        return False
    return True


def orthogonal_route(start, end, rects, tracks=(), destination=None, merge=None):
    """Try short local corridors first, then a rectilinear visibility grid."""
    xs = sorted({start[0], end[0], *(v for r in rects for v in (r[0], r[2]))})
    ys = sorted({start[1], end[1], *(v for r in rects for v in (r[1], r[3]))})
    xs = sorted(set(xs) | {a[0]+offset for a, b, _ in tracks if a[0] == b[0] for offset in (-TRACK_GAP, TRACK_GAP)})
    ys = sorted(set(ys) | {a[1]+offset for a, b, _ in tracks if a[1] == b[1] for offset in (-TRACK_GAP, TRACK_GAP)})
    clear = lambda a, b: segment_clear(a, b, rects) and tracks_clear(a, b, tracks, destination, merge)
    candidates = [[start, (start[0], end[1]), end], [start, (end[0], start[1]), end]]
    candidates += [[start, (start[0], y), (end[0], y), end] for y in ys]
    candidates += [[start, (x, start[1]), (x, end[1]), end] for x in xs]
    # Equal-length corridors must tie identically in Python and JavaScript.
    score = lambda p: round(sum(abs(a[0]-b[0])+abs(a[1]-b[1]) for a, b in zip(p, p[1:])) + BEND_COST*(len(p)-2), 6)
    candidates = [simplify(p) for p in candidates]
    candidates.sort(key=score)
    for points in candidates:
        if all(clear(a, b) for a, b in zip(points, points[1:])):
            return points
    # A* states retain incoming direction so bends have an explicit cost.
    origin = (xs.index(start[0]), ys.index(start[1]), -1)
    target = (xs.index(end[0]), ys.index(end[1]))
    serial, queue, costs, parents = count(), [], {origin: 0}, {}
    heappush(queue, (0, next(serial), 0, origin))
    while queue:
        _, _, cost, state = heappop(queue)
        if cost != costs.get(state):
            continue
        x, y, direction = state
        if (x, y) == target:
            points = []
            while state is not None:
                points.append((xs[state[0]], ys[state[1]]))
                state = parents.get(state)
            return simplify(points[::-1])
        for nx, ny, axis in ((x+1, y, 0), (x, y+1, 1), (x-1, y, 0), (x, y-1, 1)):
            if not (0 <= nx < len(xs) and 0 <= ny < len(ys)):
                continue
            a, b = (xs[x], ys[y]), (xs[nx], ys[ny])
            if not clear(a, b):
                continue
            value = round(cost + abs(a[0]-b[0])+abs(a[1]-b[1]) + (BEND_COST if direction not in (-1, axis) else 0), 6)
            other = (nx, ny, axis)
            if value < costs.get(other, float('inf')):
                costs[other], parents[other] = value, state
                heuristic = abs(b[0]-end[0])+abs(b[1]-end[1])
                heappush(queue, (round(value+heuristic, 6), next(serial), value, other))
    raise ValueError('No free corridor between graph ports')


def route_paths(boxes, edges, outputs, inputs, horizontal, returns, exits):
    """Plan execution as a network. Only shared destination pins may join."""
    ports, groups, sources = {}, {}, {}
    for i, (source, output, target, pin, execution) in enumerate(edges):
        x, y, w, h = boxes[source]
        tx, ty, tw, th = boxes[target]
        start = (x+w, y+h*outputs[source][output]) if horizontal else (x+w*outputs[source][output], y+h)
        end = (tx, ty+th*inputs[target][pin]) if horizontal else (tx+tw*inputs[target][pin], ty)
        ports[i] = start, end
        if execution:
            groups.setdefault((target, pin), []).append(i)
            sources.setdefault((source, output), []).append(i)
    departures = {i: TRACK_GAP*(slot-(len(members)-1)/2) for members in sources.values()
                  for slot, i in enumerate(members)}
    offsets = {}
    for members in groups.values():
        all_returns = all(i in returns for i in members)
        ordered = sorted(members, key=lambda i: (i in returns,
            ports[i][0][0 if horizontal else 1] * (1 if all_returns else -1), i))
        offsets.update({i: 36 + 24*slot for slot, i in enumerate(ordered)})
    merges, joins = {}, {}
    for destination, members in groups.items():
        end = ports[members[0]][1]
        distance = max(offsets[i] for i in members)
        merge = (end[0]-distance, end[1]) if horizontal else (end[0], end[1]-distance)
        merges[destination] = (merge, end) if len(members) > 1 else None
    rects = [(x-CLEARANCE, y-CLEARANCE, x+w+CLEARANCE, y+h+CLEARANCE) for x, y, w, h in boxes.values()]
    tracks, paths, approaches = [], {}, {}
    port_tracks = []
    for i, offset in offsets.items():
        start, end = ports[i]
        leave = (start[0]+36, start[1]+departures[i]) if horizontal else (start[0]+departures[i], start[1]+36)
        # Reserve the lane after divergence. A diagonal from the shared pin
        # is invisible to the parallel-track check and can strand a sibling.
        lane_start = (start[0], leave[1]) if horizontal else (leave[0], start[1])
        enter = (end[0]-offset-TRACK_GAP, end[1]) if horizontal else (end[0], end[1]-offset-TRACK_GAP)
        destination = (edges[i][2], edges[i][3])
        port_tracks.extend(((i, lane_start, leave, destination), (i, enter, end, destination)))
    # Short forward links own their local corridor before bypasses/returns.
    order = sorted((i for i, e in enumerate(edges) if e[4]), key=lambda i: (
        i in returns, sum(abs(a-b) for a, b in zip(*ports[i])), i))
    for i in order:
        source, output, target, pin, _ = edges[i]
        start, end = ports[i]
        sx, sy = start
        ex, ey = end
        leave = (sx+24, sy+departures[i]) if horizontal else (sx+departures[i], sy+24)
        enter = (ex-offsets[i], ey) if horizontal else (ex, ey-offsets[i])
        destination, merge = (target, pin), merges[target, pin]
        occupied = tracks + [(a, b, dest) for j, a, b, dest in port_tracks if j != i and j not in paths]
        route = lambda a, b: orthogonal_route(a, b, rects, occupied, destination, merge)
        if i in returns:
            label = feedback_label(start, end, boxes, horizontal, returns[i])
            a = (leave[0], label[1]+8) if horizontal else (label[0]-10, leave[1])
            b = (enter[0], label[1]+8) if horizontal else (label[0]-10, enter[1])
            middle = [*route(leave, a), *route(a, b)[1:], *route(b, enter)[1:]]
        else:
            middle = route(leave, enter)
        points = simplify([start, *middle, end])
        if not all(tracks_clear(a, b, tracks, destination, merge) for a, b in zip(points, points[1:])):
            raise ValueError(f'Execution port corridor is occupied: {source}.{output} -> {target}.{pin}')
        paths[i] = rounded_path(points)
        approaches[i] = points[-2]
        tracks.extend((a, b, destination) for a, b in zip(points, points[1:]))
    # Mark where routed lines actually converge, rather than their requested
    # approach waypoint (routing may find an earlier join on the same stem).
    for members in groups.values():
        by_position = {}
        for i in members:
            by_position.setdefault(approaches[i], []).append(i)
        first = min(p[0 if horizontal else 1] for p in by_position)
        for position, incoming in by_position.items():
            if len(incoming) > 1 or position[0 if horizontal else 1] > first:
                joins[incoming[0]] = position
    for i, (source, _, target, _, execution) in enumerate(edges):
        if not execution:
            paths[i] = edge_path(*ports[i], boxes, source, target, horizontal, False)
    return paths, joins


def rounded_path(points):
    path = f'M{points[0][0]},{points[0][1]}'
    for a, b, c in zip(points, points[1:], points[2:]):
        incoming, outgoing = abs(a[0]-b[0])+abs(a[1]-b[1]), abs(b[0]-c[0])+abs(b[1]-c[1])
        radius = min(6, incoming/2, outgoing/2)
        p = (b[0]+(a[0]-b[0])*radius/incoming, b[1]+(a[1]-b[1])*radius/incoming)
        q = (b[0]+(c[0]-b[0])*radius/outgoing, b[1]+(c[1]-b[1])*radius/outgoing)
        path += f' L{p[0]},{p[1]} Q{b[0]},{b[1]} {q[0]},{q[1]}'
    return path + f' L{points[-1][0]},{points[-1][1]}'


def edge_path(start, end, boxes, source, target, horizontal, execution, feedback_lane=None, return_offset=0):
    sx, sy = start
    ex, ey = end
    bend = max(35, ((ex-sx) if horizontal else (ey-sy))/2)
    controls = (start, (sx+bend, sy), (ex-bend, ey), end) if horizontal else (
        start, (sx, sy+bend), (ex, ey-bend), end)
    if not execution:
        if source == target:
            x, y, w, h = boxes[source]
            controls = (start, (sx+40, y+h+55), (ex-40, y+h+55), end) if horizontal else (
                start, (x+w+55, sy+40), (x+w+55, ey-40), end)
        return f'M{sx},{sy} C{controls[1][0]},{controls[1][1]} {controls[2][0]},{controls[2][1]} {ex},{ey}'
    raw = {n: (x, y, x+w, y+h) for n, (x, y, w, h) in boxes.items()}
    rects = {n: (l-CLEARANCE, t-CLEARANCE, r+CLEARANCE, b+CLEARANCE) for n, (l, t, r, b) in raw.items()}
    if feedback_lane is not None:
        # Separate return rails and port approaches from ordinary short bypasses.
        leave = (sx+36, sy) if horizontal else (sx, sy+36)
        enter = (ex-36-return_offset, ey) if horizontal else (ex, ey-36-return_offset)
        label = feedback_label(start, end, boxes, horizontal, feedback_lane)
        a = (leave[0], label[1]+8) if horizontal else (label[0]-10, leave[1])
        b = (enter[0], label[1]+8) if horizontal else (label[0]-10, enter[1])
        points = [start, *orthogonal_route(leave, a, list(rects.values())),
                  *orthogonal_route(b, enter, list(rects.values())), end]
        return rounded_path(simplify(points))
    if source != target and not any(curve_hits(controls, raw[n] if n in (source, target) else r)
                                    for n, r in rects.items()):
        return f'M{sx},{sy} C{controls[1][0]},{controls[1][1]} {controls[2][0]},{controls[2][1]} {ex},{ey}'
    leave = (sx+STUB, sy) if horizontal else (sx, sy+STUB)
    enter = (ex-STUB, ey) if horizontal else (ex, ey-STUB)
    middle = orthogonal_route(leave, enter, list(rects.values()))
    # Preserve port stubs: a back edge must leave/enter on the correct side.
    return rounded_path([start, *middle, end])
