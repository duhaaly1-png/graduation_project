import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class GpaSimulator extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const GpaSimulator({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<GpaSimulator> createState() => _GpaSimulatorState();
}

class _GpaSimulatorState extends State<GpaSimulator> {
  static const Color navy = Color(0xFF142544);
  static const Color blue = Color(0xFF2563EB);
  static const Color background = Color(0xFFF4F7FC);
  static const Color muted = Color(0xFF64748B);
  static const Color border = Color(0xFFE3EAF4);
  static const List<String> gradeOptions = [
    'A', 'A-', 'B+', 'B', 'B-', 'C+', 'C', 'C-', 'D+', 'D', 'F',
  ];

  List<Map<String, dynamic>> courses = [];
  final Map<String, String> selectedGrades = {};
  final Set<String> selectedCourses = {};
  int activeTab = 0;
  final TextEditingController currentGpaController = TextEditingController();
  final TextEditingController completedCreditsController = TextEditingController();
  final TextEditingController targetGpaController = TextEditingController();
  String? plannerError;
  double? requiredGpa;
  double? projectedBestGpa;
  int? plannedCredits;

  @override
  void dispose() {
    currentGpaController.dispose();
    completedCreditsController.dispose();
    targetGpaController.dispose();
    super.dispose();
  }

  void calculateTarget() {
    final current = double.tryParse(currentGpaController.text.trim());
    final completed = int.tryParse(completedCreditsController.text.trim());
    final target = double.tryParse(targetGpaController.text.trim());
    final upcoming = selectedCreditHours;
    if (current == null || target == null || completed == null ||
        current < 0 || current > 4 || target < 0 || target > 4 ||
        completed <= 0 || upcoming <= 0) {
      setState(() {
        plannerError = 'Enter GPAs between 0 and 4, positive completed credits, and select at least one enrolled course.';
        requiredGpa = null;
        projectedBestGpa = null;
      });
      return;
    }
    setState(() {
      plannerError = null;
      plannedCredits = upcoming;
      requiredGpa = (target * (completed + upcoming) - current * completed) / upcoming;
      projectedBestGpa = (current * completed + 4.0 * upcoming) / (completed + upcoming);
    });
  }

  void invalidatePlanner() {
    plannerError = null;
    requiredGpa = null;
    projectedBestGpa = null;
  }

  bool loading = true;
  bool calculating = false;
  String? loadError;
  String? error;
  Map<String, dynamic>? result;

  @override
  void initState() {
    super.initState();
    loadCourses();
  }

  Future<void> loadCourses() async {
    setState(() {
      loading = true;
      loadError = null;
      error = null;
      result = null;
    });
    try {
      final fetched = await ApiService.getEnrolledCourses(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );
      if (!mounted) return;
      setState(() {
        courses = fetched;
        selectedCourses
          ..clear()
          ..addAll(fetched.map((c) => c['course_id'].toString()));
        selectedGrades
          ..clear()
          ..addEntries(fetched.map((c) =>
              MapEntry(c['course_id'].toString(), 'A')));
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => loadError = _message(e));
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  String _message(Object e) => e.toString().replaceFirst('Exception: ', '');

  int get selectedCreditHours => courses
      .where((c) => selectedCourses.contains(c['course_id'].toString()))
      .fold<int>(0, (sum, c) => sum + ((c['credit_hours'] as num?)?.toInt() ?? 0));

  void invalidateResult() {
    result = null;
    error = null;
    invalidatePlanner();
  }

  Future<void> calculate() async {
    if (selectedCourses.isEmpty) {
      setState(() => error = 'Select at least one course to calculate your GPA.');
      return;
    }
    setState(() {
      calculating = true;
      error = null;
      result = null;
    });
    try {
      final chosen = courses
          .map((c) => c['course_id'].toString())
          .where(selectedCourses.contains)
          .map((code) => <String, String>{
                'course_id': code,
                'expected_grade': selectedGrades[code] ?? 'A',
              })
          .toList();
      final data = await ApiService.simulateGpa(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
        courses: chosen,
      );
      if (!mounted) return;
      setState(() => result = data);
    } catch (e) {
      if (!mounted) return;
      setState(() => error = _message(e));
    } finally {
      if (mounted) setState(() => calculating = false);
    }
  }

  Widget _panel({required Widget child, EdgeInsets padding = const EdgeInsets.all(22)}) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: border),
        boxShadow: const [
          BoxShadow(color: Color(0x090F172A), blurRadius: 18, offset: Offset(0, 6)),
        ],
      ),
      child: child,
    );
  }

  Widget _stat(String label, String value, IconData icon) {
    return Row(
      children: [
        Container(
          padding: const EdgeInsets.all(11),
          decoration: BoxDecoration(
            color: const Color(0xFFEAF1FF),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Icon(icon, color: blue, size: 20),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(color: muted, fontSize: 12)),
              const SizedBox(height: 3),
              Text(value, style: const TextStyle(
                color: navy, fontSize: 20, fontWeight: FontWeight.w800,
              )),
            ],
          ),
        ),
      ],
    );
  }

  Widget _courseCard(Map<String, dynamic> course) {
    final code = course['course_id'].toString();
    final name = (course['course_name'] ?? code).toString();
    final credits = (course['credit_hours'] as num?)?.toInt() ?? 0;
    final selected = selectedCourses.contains(code);
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
      decoration: BoxDecoration(
        color: selected ? const Color(0xFFFAFCFF) : Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: selected ? const Color(0xFFBBD0FF) : border),
      ),
      child: Row(
        children: [
          Checkbox(
            value: selected,
            activeColor: blue,
            onChanged: calculating ? null : (checked) {
              setState(() {
                if (checked == true) {
                  selectedCourses.add(code);
                } else {
                  selectedCourses.remove(code);
                }
                invalidateResult();
              });
            },
          ),
          const SizedBox(width: 5),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(name, style: const TextStyle(
                  color: navy, fontSize: 15, fontWeight: FontWeight.w700,
                )),
                const SizedBox(height: 5),
                Text('$code  •  $credits credit hours',
                    style: const TextStyle(color: muted, fontSize: 12)),
              ],
            ),
          ),
          const SizedBox(width: 8),
          SizedBox(
            width: 88,
            child: DropdownButtonFormField<String>(
              initialValue: selectedGrades[code],
              isExpanded: true,
              decoration: InputDecoration(
                isDense: true,
                contentPadding: const EdgeInsets.symmetric(horizontal: 11, vertical: 12),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(10),
                  borderSide: const BorderSide(color: border),
                ),
              ),
              items: gradeOptions
                  .map((grade) => DropdownMenuItem(value: grade, child: Text(grade)))
                  .toList(),
              onChanged: calculating || !selected ? null : (grade) {
                if (grade == null) return;
                setState(() {
                  selectedGrades[code] = grade;
                  invalidateResult();
                });
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _resultCard() {
    final gpa = (result?['simulated_gpa'] as num?)?.toDouble();
    final credits = result?['total_credits'];
    return _panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.auto_graph_rounded, color: blue, size: 22),
              SizedBox(width: 9),
              Text('Your simulated result', style: TextStyle(
                fontSize: 18, color: navy, fontWeight: FontWeight.w800,
              )),
            ],
          ),
          const SizedBox(height: 22),
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.end,
            spacing: 12,
            runSpacing: 8,
            children: [
              Text(gpa == null ? '—' : gpa.toStringAsFixed(2),
                  style: const TextStyle(
                    color: blue, fontSize: 52, fontWeight: FontWeight.w800, height: 1,
                  )),
              const Padding(
                padding: EdgeInsets.only(bottom: 5),
                child: Text('/ 4.00', style: TextStyle(
                  color: muted, fontSize: 22, fontWeight: FontWeight.w600,
                )),
              ),
            ],
          ),
          const SizedBox(height: 17),
          ClipRRect(
            borderRadius: BorderRadius.circular(10),
            child: LinearProgressIndicator(
              value: gpa == null ? 0 : (gpa / 4).clamp(0.0, 1.0),
              minHeight: 10,
              backgroundColor: const Color(0xFFE8EFFB),
              valueColor: const AlwaysStoppedAnimation<Color>(blue),
            ),
          ),
          const SizedBox(height: 16),
          Text('Based on $credits selected credit hours',
              style: const TextStyle(color: navy, fontWeight: FontWeight.w600)),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFF0FDF4),
              borderRadius: BorderRadius.circular(10),
            ),
            child: const Row(
              children: [
                Icon(Icons.verified_user_outlined, color: Color(0xFF15803D), size: 19),
                SizedBox(width: 9),
                Expanded(child: Text(
                  'This is a what-if calculation. Your academic record has not changed.',
                  style: TextStyle(color: Color(0xFF166534), fontSize: 12),
                )),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _plannerField(String label, String hint, TextEditingController controller) {
    return TextField(
      controller: controller,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      onChanged: (_) => setState(invalidatePlanner),
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        filled: true,
        fillColor: const Color(0xFFFAFCFF),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      ),
    );
  }

  Widget _targetPlanner() {
    final required = requiredGpa;
    final best = projectedBestGpa;
    final feasible = required != null && required <= 4.0 + 1e-9;
    final alreadyMet = required != null && required <= 0;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _panel(child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Set your cumulative GPA goal', style: TextStyle(
              color: navy, fontSize: 19, fontWeight: FontWeight.w800,
            )),
            const SizedBox(height: 8),
            const Text(
              'Your current cumulative GPA is not yet available from finalized records. Enter your own values for planning; nothing is saved.',
              style: TextStyle(color: muted, fontSize: 13),
            ),
            const SizedBox(height: 22),
            LayoutBuilder(builder: (context, constraints) {
              final fields = [
                _plannerField('Current cumulative GPA', 'e.g. 3.20', currentGpaController),
                _plannerField('Completed graded credits', 'e.g. 60', completedCreditsController),
                _plannerField('Target cumulative GPA', 'e.g. 3.40', targetGpaController),
              ];
              if (constraints.maxWidth < 690) {
                return Column(children: [
                  for (final field in fields) ...[field, const SizedBox(height: 14)],
                ]);
              }
              return Row(children: [
                for (var i = 0; i < fields.length; i++) ...[
                  Expanded(child: fields[i]),
                  if (i != fields.length - 1) const SizedBox(width: 12),
                ],
              ]);
            }),
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFFEAF1FF),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(children: [
                const Icon(Icons.menu_book_outlined, color: blue),
                const SizedBox(width: 10),
                Expanded(child: Text(
                  'Next semester: $selectedCreditHours selected credits from ${selectedCourses.length} enrolled courses. Switch to Semester Simulator to change the selection.',
                  style: const TextStyle(color: navy),
                )),
              ]),
            ),
            const SizedBox(height: 20),
            FilledButton.icon(
              onPressed: loading || loadError != null ? null : calculateTarget,
              style: FilledButton.styleFrom(
                backgroundColor: blue,
                padding: const EdgeInsets.symmetric(vertical: 18),
              ),
              icon: const Icon(Icons.flag_outlined),
              label: const Text('Calculate required semester GPA'),
            ),
            if (plannerError != null) ...[
              const SizedBox(height: 14),
              Text(plannerError!, style: const TextStyle(color: Colors.red)),
            ],
          ],
        )),
        if (required != null && best != null) ...[
          const SizedBox(height: 20),
          _panel(child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Your GPA target analysis', style: TextStyle(
                color: navy, fontSize: 19, fontWeight: FontWeight.w800,
              )),
              const SizedBox(height: 14),
              Text(alreadyMet ? '0.00 or higher' : required.toStringAsFixed(2),
                style: TextStyle(
                  color: feasible ? blue : const Color(0xFFB91C1C),
                  fontSize: 42, fontWeight: FontWeight.w800,
                ),
              ),
              const Text('Required GPA for the upcoming semester',
                style: TextStyle(color: muted)),
              const SizedBox(height: 16),
              Text(alreadyMet
                ? 'Your target is achievable even with a 0.00 GPA this semester.'
                : feasible
                  ? 'Your target is mathematically achievable this semester.'
                  : 'Your target is not achievable in one semester on a 4.00 scale.',
                style: TextStyle(
                  color: feasible ? const Color(0xFF15803D) : const Color(0xFFB91C1C),
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 12),
              Text('Highest possible cumulative GPA after $plannedCredits credits: ${best.toStringAsFixed(2)} / 4.00',
                style: const TextStyle(color: navy)),
              const SizedBox(height: 10),
              const Text('Assumes all completed credits count toward GPA, all upcoming credits are graded, and no retake/replacement rules apply.',
                style: TextStyle(color: muted, fontSize: 12)),
            ],
          )),
        ],
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      appBar: AppBar(
        backgroundColor: navy,
        foregroundColor: Colors.white,
        elevation: 0,
        title: const Text('GPA Simulator', style: TextStyle(fontWeight: FontWeight.w700)),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1060),
          child: ListView(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 28),
            children: [
              Container(
                padding: const EdgeInsets.all(26),
                decoration: BoxDecoration(
                  gradient: const LinearGradient(
                    colors: [Color(0xFF162B52), Color(0xFF2454B9)],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  ),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 18,
                  runSpacing: 16,
                  children: [
                    const Icon(Icons.school_outlined, color: Colors.white, size: 40),
                    const Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Plan your GPA ',
                            style: TextStyle(color: Colors.white, fontSize: 24,
                                fontWeight: FontWeight.w800)),
                        SizedBox(height: 7),
                        Text('Explore different grades and see your potential semester GPA.',
                            style: TextStyle(color: Color(0xFFDCE8FF), fontSize: 14)),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              _panel(
                padding: const EdgeInsets.all(8),
                child: Row(children: [
                  for (var i = 0; i < 2; i++)
                    Expanded(child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 3),
                      child: TextButton.icon(
                        onPressed: () => setState(() => activeTab = i),
                        style: TextButton.styleFrom(
                          backgroundColor: activeTab == i ? const Color(0xFFEAF1FF) : Colors.white,
                          foregroundColor: activeTab == i ? blue : muted,
                          padding: const EdgeInsets.symmetric(vertical: 15),
                        ),
                        icon: Icon(i == 0 ? Icons.calculate_outlined : Icons.flag_outlined),
                        label: Text(i == 0 ? 'Semester Simulator' : 'Target Planner'),
                      ),
                    )),
                ]),
              ),
              const SizedBox(height: 20),
              if (activeTab == 0) ...[
              _panel(
                child: LayoutBuilder(builder: (context, constraints) {
                  final stats = [
                    _stat('Enrolled courses', '${courses.length}', Icons.menu_book_outlined),
                    _stat('Selected courses', '${selectedCourses.length}', Icons.check_circle_outline),
                    _stat('Selected credits', '$selectedCreditHours', Icons.workspace_premium_outlined),
                  ];
                  if (constraints.maxWidth < 550) {
                    return Column(
                      children: [
                        for (var i = 0; i < stats.length; i++) ...[
                          stats[i],
                          if (i < stats.length - 1) const SizedBox(height: 18),
                        ],
                      ],
                    );
                  }
                  return Row(children: [
                    for (var i = 0; i < stats.length; i++) ...[
                      Expanded(child: stats[i]),
                      if (i < stats.length - 1) const SizedBox(width: 12),
                    ],
                  ]);
                }),
              ),
              const SizedBox(height: 20),
              _panel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Choose your expected grades',
                        style: TextStyle(color: navy, fontSize: 19,
                            fontWeight: FontWeight.w800)),
                    const SizedBox(height: 7),
                    const Text('Select the courses you want to include, then set a grade for each.',
                        style: TextStyle(color: muted, fontSize: 13)),
                    const SizedBox(height: 20),
                    if (loading)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 34),
                        child: Center(child: CircularProgressIndicator()),
                      )
                    else if (loadError != null) ...[
                      Text(loadError!, style: const TextStyle(color: Colors.red)),
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        onPressed: loadCourses,
                        icon: const Icon(Icons.refresh),
                        label: const Text('Retry loading courses'),
                      ),
                    ] else if (courses.isEmpty)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 25),
                        child: Center(child: Text('No enrolled courses found.',
                            style: TextStyle(color: muted))),
                      )
                    else ...[
                      for (final course in courses) _courseCard(course),
                      const SizedBox(height: 8),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          style: FilledButton.styleFrom(
                            backgroundColor: blue,
                            padding: const EdgeInsets.symmetric(vertical: 18),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                            ),
                          ),
                          onPressed: calculating || selectedCourses.isEmpty ? null : calculate,
                          icon: calculating
                              ? const SizedBox(width: 18, height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2,
                                      color: Colors.white))
                              : const Icon(Icons.calculate_outlined),
                          label: Text(calculating ? 'Calculating...' : 'Calculate my GPA',
                              style: const TextStyle(fontWeight: FontWeight.w700)),
                        ),
                      ),
                    ],
                    if (error != null) ...[
                      const SizedBox(height: 14),
                      Text(error!, style: const TextStyle(color: Colors.red)),
                    ],
                  ],
                ),
              ),
              if (result != null) ...[
                const SizedBox(height: 20),
                _resultCard(),
              ],
              ] else ...[
                _targetPlanner(),
              ],
              const SizedBox(height: 26),
            ],
          ),
        ),
      ),
    );
  }
}
