import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../../services/api_service.dart';

class PrerequisiteTreePage extends StatefulWidget {
  final String studentId;
  final String accessToken;
  const PrerequisiteTreePage({super.key, required this.studentId, required this.accessToken});
  @override
  State<PrerequisiteTreePage> createState() => _PrerequisiteTreePageState();
}

class _PrerequisiteTreePageState extends State<PrerequisiteTreePage> {
  static const navy = Color(0xFF152542);
  static const blue = Color(0xFF2563EB);
  static const bg = Color(0xFFF4F7FC);
  static const double cardW = 242, cardH = 104;
  late Future<Map<String, dynamic>> _future;
  final _controller = TransformationController();
  final _searchController = TextEditingController();
  String _search = '';
  String? _selected;
  bool _focused = true;
  bool _includeDependents = false;
  bool _fitPending = true;
  bool _showLegend = true;

  @override
  void initState() {
    super.initState();
    _future = ApiService.getPrerequisiteTree(studentId: widget.studentId, accessToken: widget.accessToken);
  }

  @override
  void dispose() {
    _controller.dispose();
    _searchController.dispose();
    super.dispose();
  }

  Color _color(String status) => switch (status) {
    'completed' => const Color(0xFF64748B),
    'in_progress' => const Color(0xFF2563EB),
    'eligible' => const Color(0xFF16A34A),
    'locked' => const Color(0xFFDC2626),
    _ => const Color(0xFF64748B),
  };

  String _status(String status) => status.replaceAll('_', ' ').toUpperCase();

  Set<String> _visibleIds(List<Map<String, dynamic>> nodes, List<Map<String, dynamic>> edges) {
    final ids = nodes.map((e) => e['id'].toString()).toSet();
    if (!_focused || _selected == null || !ids.contains(_selected)) return ids;
    final incoming = <String, List<String>>{};
    final outgoing = <String, List<String>>{};
    for (final edge in edges) {
      final a = edge['from'].toString(), b = edge['to'].toString();
      incoming.putIfAbsent(b, () => []).add(a);
      outgoing.putIfAbsent(a, () => []).add(b);
    }
    final visible = <String>{_selected!};
    void walk(String id, Map<String, List<String>> adjacency) {
      for (final next in adjacency[id] ?? <String>[]) {
        if (ids.contains(next) && visible.add(next)) walk(next, adjacency);
      }
    }
    walk(_selected!, incoming);
    if (_includeDependents) walk(_selected!, outgoing);
    return visible;
  }

  Set<String> _ancestors(String? id, List<Map<String, dynamic>> edges) {
    if (id == null) return {};
    final incoming = <String, List<String>>{};
    for (final e in edges) {
      incoming.putIfAbsent(e['to'].toString(), () => []).add(e['from'].toString());
    }
    final visited = <String>{};
    void visit(String current) {
      for (final parent in incoming[current] ?? <String>[]) {
        if (visited.add(parent)) visit(parent);
      }
    }
    visit(id);
    return visited;
  }

  // Lay out the actual API edges. Never infer a relationship from
  // proximity, course codes, or visual rows.
  Map<String, Offset> _layout(
    List<Map<String, dynamic>> nodes,
    List<Map<String, dynamic>> edges,
  ) {
    final ids = nodes.map((n) => n['id'].toString()).toSet();
    final parents = <String, List<String>>{
      for (final id in ids) id: <String>[],
    };
    final children = <String, List<String>>{
      for (final id in ids) id: <String>[],
    };
    for (final e in edges) {
      final from = e['from'].toString();
      final to = e['to'].toString();
      if (!ids.contains(from) || !ids.contains(to)) continue;
      parents[to]!.add(from);
      children[from]!.add(to);
    }

    // Longest-path layering: every prerequisite must be to the LEFT
    // of the course requiring it. Cycles are rejected rather than drawn
    // as misleading arrows.
    final state = <String, int>{};
    final levels = <String, int>{};
    int rank(String id) {
      if (state[id] == 1) {
        throw StateError('Curriculum contains a prerequisite cycle at $id');
      }
      if (state[id] == 2) return levels[id]!;
      state[id] = 1;
      var result = 0;
      for (final parent in parents[id]!) {
        result = math.max(result, rank(parent) + 1);
      }
      state[id] = 2;
      levels[id] = result;
      return result;
    }
    for (final id in ids) {
      rank(id);
    }

    final columns = <int, List<String>>{};
    for (final id in ids) {
      columns.putIfAbsent(levels[id]!, () => []).add(id);
    }
    final orderedRanks = columns.keys.toList()..sort();
    for (final r in orderedRanks) {
      columns[r]!.sort();
    }

    // Barycentric passes reduce crossing while preserving ALL edges.
    for (var pass = 0; pass < 6; pass++) {
      for (final r in orderedRanks.skip(1)) {
        final previousOrder = <String, int>{};
        for (final other in orderedRanks.where((v) => v < r)) {
          for (var i = 0; i < columns[other]!.length; i++) {
            previousOrder[columns[other]![i]] = i;
          }
        }
        double score(String id) {
          final p = parents[id]!.where(previousOrder.containsKey).toList();
          if (p.isEmpty) return columns[r]!.indexOf(id).toDouble();
          return p.map((v) => previousOrder[v]!.toDouble()).reduce((a, b) => a + b) / p.length;
        }
        final scores = {for (final id in columns[r]!) id: score(id)};
        columns[r]!.sort((a, b) => scores[a]!.compareTo(scores[b]!));
      }
      for (final r in orderedRanks.reversed.skip(1)) {
        final nextOrder = <String, int>{};
        for (final other in orderedRanks.where((v) => v > r)) {
          for (var i = 0; i < columns[other]!.length; i++) {
            nextOrder[columns[other]![i]] = i;
          }
        }
        double score(String id) {
          final c = children[id]!.where(nextOrder.containsKey).toList();
          if (c.isEmpty) return columns[r]!.indexOf(id).toDouble();
          return c.map((v) => nextOrder[v]!.toDouble()).reduce((a, b) => a + b) / c.length;
        }
        final scores = {for (final id in columns[r]!) id: score(id)};
        columns[r]!.sort((a, b) => scores[a]!.compareTo(scores[b]!));
      }
    }

    if (columns.isEmpty) return {};
    final maxCount = columns.values.map((v) => v.length).reduce(math.max);
    final result = <String, Offset>{};
    final verticalStep = _focused ? cardH + 34.0 : cardH + 26.0;
    final horizontalStep = _focused ? cardW + 110.0 : cardW + 92.0;
    for (final r in orderedRanks) {
      final col = columns[r]!;
      final top = 64.0 + (maxCount - col.length) * verticalStep / 2;
      for (var i = 0; i < col.length; i++) {
        result[col[i]] = Offset(
          60 + r * horizontalStep,
          top + i * verticalStep,
        );
      }
    }
    return result;
  }

  void _fit(Size viewport, Size content) {
    if (viewport.width <= 0 || viewport.height <= 0) return;
    final scale = math.min(1.15, math.max(0.18, math.min((viewport.width - 48) / content.width, (viewport.height - 48) / content.height)));
    final dx = (viewport.width - content.width * scale) / 2;
    final dy = (viewport.height - content.height * scale) / 2;
    _controller.value = Matrix4.identity()..translate(dx, dy)..scale(scale);
  }

  void _select(String id) {
    setState(() {
      _selected = id;
      _fitPending = true;
      _search = '';
      _searchController.clear();
    });
  }

  void _zoom(double factor) {
    final matrix = _controller.value.clone();
    final currentScale = matrix.getMaxScaleOnAxis();
    final target = (currentScale * factor).clamp(0.12, 2.5);
    matrix.scale(target / currentScale);
    _controller.value = matrix;
  }

  Widget _summaryChip(String label, dynamic value, Color color) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 9),
    decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: const Color(0xFFE3E9F3))),
    child: Row(mainAxisSize: MainAxisSize.min, children: [
      CircleAvatar(radius: 4, backgroundColor: color), const SizedBox(width: 8),
      Text('$label  $value', style: const TextStyle(fontWeight: FontWeight.w600, color: navy, fontSize: 12)),
    ]),
  );

  Widget _details(Map<String, dynamic>? node, Map<String, Map<String, dynamic>> byId, List<Map<String, dynamic>> edges) {
    if (node == null) return const Center(child: Padding(padding: EdgeInsets.all(24), child: Text('Select a course to explore its academic pathway.')));
    final id = node['id'].toString();
    final prerequisites = (node['prerequisites'] as List? ?? []).map((e) => e.toString()).toList();
    final dependents = edges.where((e) => e['from'].toString() == id).map((e) => e['to'].toString()).toSet().toList()..sort();
    final status = node['status'].toString();
    Widget link(String code) => ListTile(
      contentPadding: EdgeInsets.zero, dense: true,
      title: Text(byId[code]?['label']?.toString() ?? code, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
      subtitle: Text(code), trailing: const Icon(Icons.arrow_forward_ios, size: 13),
      onTap: byId.containsKey(code) ? () => _select(code) : null,
    );
    return ListView(padding: const EdgeInsets.all(20), children: [
      const Text('COURSE DETAILS', style: TextStyle(color: Color(0xFF8794AB), letterSpacing: 1.4, fontSize: 11, fontWeight: FontWeight.bold)),
      const SizedBox(height: 16),
      Text(node['label'].toString(), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: navy)),
      const SizedBox(height: 12),
      Text('$id  •  ${node['credits']} credit hours', style: const TextStyle(color: Color(0xFF65748B))),
      const SizedBox(height: 12),
      Align(alignment: Alignment.centerLeft, child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
        decoration: BoxDecoration(color: _color(status).withValues(alpha: 0.10), borderRadius: BorderRadius.circular(20)),
        child: Text(_status(status), style: TextStyle(color: _color(status), fontSize: 12, fontWeight: FontWeight.bold)),
      )),
      const Divider(height: 36),
      Text('Prerequisites (${prerequisites.length})', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: navy)),
      if (prerequisites.isEmpty) const Padding(padding: EdgeInsets.symmetric(vertical: 14), child: Text('No course prerequisites')),
      ...prerequisites.map(link),
      const Divider(height: 32),
      Text('Unlocks / leads to (${dependents.length})', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: navy)),
      if (dependents.isEmpty) const Padding(padding: EdgeInsets.symmetric(vertical: 14), child: Text('No dependent courses')),
      ...dependents.map(link),
      const SizedBox(height: 20),
      const Text('Course eligibility is provisional until completed-course history is verified.', style: TextStyle(fontSize: 12, color: Color(0xFF78869A))),
    ]);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: bg,
    appBar: AppBar(backgroundColor: Colors.white, foregroundColor: navy, elevation: 0,
      title: const Text('Academic Pathways', style: TextStyle(fontWeight: FontWeight.bold))),
    body: FutureBuilder<Map<String, dynamic>>(future: _future, builder: (context, snapshot) {
      if (snapshot.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
      if (snapshot.hasError) return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
        const Text('Unable to load your curriculum.'), const SizedBox(height: 10),
        Text('${snapshot.error}', textAlign: TextAlign.center),
        TextButton(onPressed: () => setState(() => _future = ApiService.getPrerequisiteTree(studentId: widget.studentId, accessToken: widget.accessToken)), child: const Text('Retry')),
      ]));
      final data = snapshot.data!;
      final nodes = (data['nodes'] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
      final edges = (data['edges'] as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
      final byId = {for (final n in nodes) n['id'].toString(): n};
      final selectedId = _selected ?? (byId.containsKey('01401N') ? '01401N' : (nodes.isNotEmpty ? nodes.first['id'].toString() : null));
      // First visit opens an illustrative course pathway, rather than all 55 tiny nodes.
      if (_selected == null && selectedId != null) {
        WidgetsBinding.instance.addPostFrameCallback((_) { if (mounted && _selected == null) _select(selectedId); });
      }
      final visible = _visibleIds(nodes, edges);
      final displayNodes = nodes.where((n) => visible.contains(n['id'].toString())).toList();
      final displayEdges = edges.where((e) => visible.contains(e['from'].toString()) && visible.contains(e['to'].toString())).toList();
      final positions = _layout(displayNodes, displayEdges);
      final ancestorIds = _ancestors(selectedId, edges);
      final highlightedIds = <String>{...ancestorIds, if (selectedId != null) selectedId};
      final maxX = positions.values.fold<double>(0, (v, p) => math.max(v, p.dx));
      final maxY = positions.values.fold<double>(0, (v, p) => math.max(v, p.dy));
      final contentSize = Size(math.max(900, maxX + cardW + 52), math.max(520, maxY + cardH + 60));
      final summary = data['summary'] as Map<String, dynamic>;
      final matches = nodes.where((n) => '${n['id']} ${n['label']}'.toLowerCase().contains(_search.toLowerCase())).take(8).toList();
      final panel = Container(margin: const EdgeInsets.fromLTRB(0, 12, 12, 12),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(18), border: Border.all(color: const Color(0xFFE4EAF3))),
        child: _details(byId[selectedId], byId, edges));
      final graph = Column(children: [
        Padding(padding: const EdgeInsets.fromLTRB(16, 12, 16, 6), child: Wrap(spacing: 8, runSpacing: 8, children: [
          _summaryChip('Courses', summary['total_courses'], navy),
          _summaryChip('Completed', summary['completed'], const Color(0xFF64748B)),
          _summaryChip('In progress', summary['in_progress'], blue),
          _summaryChip('Eligible', summary['eligible'], const Color(0xFF16A34A)),
          _summaryChip('Locked', summary['locked'], const Color(0xFFDC2626)),
        ])),
        Padding(padding: const EdgeInsets.fromLTRB(16, 10, 16, 10), child: Row(children: [
          Expanded(child: TextField(controller: _searchController, onChanged: (v) => setState(() => _search = v),
            decoration: InputDecoration(hintText: 'Find a course or code...', prefixIcon: const Icon(Icons.search), filled: true, fillColor: Colors.white,
              isDense: true, border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFE2E8F0))),
              suffixIcon: _search.isEmpty ? null : IconButton(icon: const Icon(Icons.close), onPressed: () { _searchController.clear(); setState(() => _search = ''); })))),
          const SizedBox(width: 10),
          const SizedBox(width: 6),
          Tooltip(message: 'Zoom out', child: IconButton.filledTonal(onPressed: () => _zoom(0.8), icon: const Icon(Icons.remove))),
          Tooltip(message: 'Zoom in', child: IconButton.filledTonal(onPressed: () => _zoom(1.25), icon: const Icon(Icons.add))),
          Tooltip(message: 'Fit graph', child: IconButton.filledTonal(onPressed: () => setState(() => _fitPending = true), icon: const Icon(Icons.fit_screen))),
        ])),
        if (_search.trim().isNotEmpty)
          Container(constraints: const BoxConstraints(maxHeight: 190), margin: const EdgeInsets.symmetric(horizontal: 16),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12)),
            child: matches.isEmpty ? const Padding(padding: EdgeInsets.all(16), child: Text('No matching courses')) :
              ListView(shrinkWrap: true, children: [for (final n in matches) ListTile(dense: true, title: Text(n['label'].toString()), subtitle: Text(n['id'].toString()), onTap: () => _select(n['id'].toString()))])),
        Padding(padding: const EdgeInsets.symmetric(horizontal: 16), child: Row(children: [
          SegmentedButton<bool>(segments: const [ButtonSegment(value: true, label: Text('Focused'), icon: Icon(Icons.account_tree_outlined)), ButtonSegment(value: false, label: Text('Full curriculum'), icon: Icon(Icons.grid_view))],
            selected: {_focused}, onSelectionChanged: (values) => setState(() { _focused = values.first; _fitPending = true; })),
          if (_focused) ...[
            const SizedBox(width: 8),
            Flexible(child: FilterChip(label: const Text('Show dependent courses'), selected: _includeDependents,
              onSelected: (value) => setState(() { _includeDependents = value; _fitPending = true; }))),
          ],
        ])),
        Padding(padding: const EdgeInsets.fromLTRB(16, 8, 16, 8), child: Row(children: [
          const Icon(Icons.info_outline, size: 16, color: Color(0xFF65748B)),
          const SizedBox(width: 7),
          Expanded(child: Text(
            _focused
              ? 'Showing every prerequisite of the selected course${_includeDependents ? ' and all downstream courses' : ''}. Blue paths lead to your selection.'
              : 'All official curriculum relationships are shown. Select a course to highlight its prerequisite chain.',
            style: const TextStyle(fontSize: 12, color: Color(0xFF65748B)),
          )),
          TextButton(onPressed: () => setState(() => _showLegend = !_showLegend), child: Text(_showLegend ? 'Hide legend' : 'Show legend')),
        ])),
        if (_showLegend)
          Padding(padding: const EdgeInsets.fromLTRB(16, 0, 16, 10), child: Wrap(spacing: 14, runSpacing: 6, children: [
            _legend('Completed', const Color(0xFF64748B)),
            _legend('In progress', blue),
            _legend('Eligible', const Color(0xFF16A34A)),
            _legend('Locked', const Color(0xFFDC2626)),
          ])),
        Expanded(child: LayoutBuilder(builder: (context, box) {
          final viewport = Size(box.maxWidth, box.maxHeight);
          if (_fitPending) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (!mounted) return;
              _fit(viewport, contentSize);
              _fitPending = false;
            });
          }
          return Container(margin: const EdgeInsets.fromLTRB(16, 0, 16, 8), clipBehavior: Clip.antiAlias,
            decoration: BoxDecoration(color: const Color(0xFFF9FBFF), borderRadius: BorderRadius.circular(18), border: Border.all(color: const Color(0xFFE2E8F0))),
            child: InteractiveViewer(transformationController: _controller, constrained: false, minScale: 0.12, maxScale: 2.5,
              boundaryMargin: const EdgeInsets.all(1000),
              child: SizedBox(width: contentSize.width, height: contentSize.height, child: Stack(children: [
                CustomPaint(size: contentSize, painter: _PathPainter(positions, displayEdges, selectedId, ancestorIds, cardW, cardH)),
                for (final n in displayNodes)
                  Positioned(left: positions[n['id'].toString()]!.dx, top: positions[n['id'].toString()]!.dy, width: cardW, height: cardH,
                    child: _courseCard(n, selectedId == n['id'].toString(), !_focused && !highlightedIds.contains(n['id'].toString()))),
              ]))),
          );
        })),
        const Padding(padding: EdgeInsets.only(bottom: 10), child: Text('Drag to pan  •  Scroll to zoom  •  Click a course to explore', style: TextStyle(color: Color(0xFF8290A5), fontSize: 12))),
      ]);
      return LayoutBuilder(builder: (context, constraints) => constraints.maxWidth >= 940
        ? Row(children: [Expanded(child: graph), SizedBox(width: 335, child: panel)])
        : Column(children: [Expanded(child: graph), SizedBox(height: 245, child: panel)]));
    }),
  );

  Widget _legend(String label, Color color) => Row(mainAxisSize: MainAxisSize.min, children: [
    Container(width: 9, height: 9, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
    const SizedBox(width: 5),
    Text(label, style: const TextStyle(fontSize: 11, color: Color(0xFF65748B))),
  ]);

  Widget _courseCard(Map<String, dynamic> node, bool selected, bool dimmed) {
    final status = node['status'].toString();
    final color = _color(status);
    return Opacity(opacity: dimmed ? 0.42 : 1, child: Material(color: Colors.white, elevation: selected ? 8 : 2, shadowColor: navy.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(14),
      child: InkWell(borderRadius: BorderRadius.circular(14), onTap: () => _select(node['id'].toString()),
        child: Container(padding: const EdgeInsets.all(12), decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(14), border: Border.all(color: selected ? blue : const Color(0xFFE2E8F0), width: selected ? 2.5 : 1)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)), const SizedBox(width: 7),
              Expanded(child: Text(node['id'].toString(), style: const TextStyle(color: Color(0xFF64748B), fontSize: 11, fontWeight: FontWeight.w600))),
              if (selected) const Icon(Icons.check_circle, size: 15, color: blue)]),
            const SizedBox(height: 7),
            Expanded(child: Text(node['label'].toString(), maxLines: 2, overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: navy))),
            Text(_status(status), style: TextStyle(color: color, fontSize: 10, fontWeight: FontWeight.bold)),
          ]),
        ),
      ),
    ));
  }
}

class _PathPainter extends CustomPainter {
  final Map<String, Offset> positions;
  final List<Map<String, dynamic>> edges;
  final String? selected;
  final Set<String> ancestors;
  final double width, height;
  _PathPainter(this.positions, this.edges, this.selected, this.ancestors, this.width, this.height);
  @override
  void paint(Canvas canvas, Size size) {
    for (final edge in edges) {
      final aId = edge['from'].toString(), bId = edge['to'].toString();
      final a = positions[aId], b = positions[bId];
      if (a == null || b == null) continue;
      // Highlight all upstream prerequisite arrows, not just adjacent edges.
      final active = (bId == selected && ancestors.contains(aId)) ||
          (ancestors.contains(aId) && ancestors.contains(bId));
      final paint = Paint()
        ..color = (active ? const Color(0xFF2563EB) : const Color(0xFFCED7E5))
        ..strokeWidth = (active ? 2.8 : 1.1)
        ..style = PaintingStyle.stroke;
      // Rightward arrow: prerequisite (source) -> dependent course (target).
      // The endpoint is at the LEFT border of the target card.
      final start = Offset(a.dx + width, a.dy + height / 2);
      final end = Offset(b.dx, b.dy + height / 2);
      final dx = math.max(28.0, (end.dx - start.dx) * 0.45);
      final path = Path()
        ..moveTo(start.dx, start.dy)
        ..cubicTo(start.dx + dx, start.dy,
                   end.dx - dx, end.dy, end.dx, end.dy);
      canvas.drawPath(path, paint);
      // Filled arrowhead pointing RIGHT, exactly at the dependent card.
      final arrowPaint = Paint()
        ..color = paint.color
        ..style = PaintingStyle.fill;
      final arrow = Path()
        ..moveTo(end.dx, end.dy)
        ..lineTo(end.dx - 9, end.dy - 5)
        ..lineTo(end.dx - 9, end.dy + 5)
        ..close();
      canvas.drawPath(arrow, arrowPaint);
    }
  }
  @override
  bool shouldRepaint(covariant _PathPainter old) => old.positions != positions || old.edges != edges || old.selected != selected || old.ancestors != ancestors;
}

