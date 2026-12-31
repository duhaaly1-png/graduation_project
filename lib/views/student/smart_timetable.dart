import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class SmartTimetable extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const SmartTimetable({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<SmartTimetable> createState() => _SmartTimetableState();
}

class _SmartTimetableState extends State<SmartTimetable> {
  static const Color navy = Color(0xFF172B4D);
  static const Color blue = Color(0xFF4169E1);
  static const Color background = Color(0xFFF7F8FC);
  static const Color green = Color(0xFF25865A);

  static const List<String> days = [
    'Sunday',
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
  ];

  static const List<String> periodTimes = [
    '08:30 - 10:30',
    '10:45 - 12:45',
    '13:00 - 15:00',
    '15:15 - 17:15',
  ];

  // MY TIMETABLE

  Map<String, dynamic>? personalData;
  bool personalLoading = true;
  String? personalError;

  // ALL GROUPS

  Map<String, dynamic>? filtersData;
  Map<String, dynamic>? groupData;

  bool filtersLoading = true;
  bool groupLoading = false;

  String? filtersError;
  String? groupError;

  String? departmentId;
  int? yearLevel;
  int? groupNumber;
  String? subgroup;

  int groupRequestId = 0;

  // AI OPTIMIZATION

  String optimizationMode = 'current_courses';
  String preferredPeriod = 'Any';
  String density = 'balanced';

  final Set<String> preferredDaysOff = {};

  int targetCredits = 18;
  bool allowGroupMixing = true;

  final TextEditingController excludedSectionsController =
      TextEditingController();

  bool optimizationLoading = false;
  String? optimizationError;

  Map<String, dynamic>? optimizationData;

  int selectedOptionIndex = 0;

  @override
  void initState() {
    super.initState();

    loadPersonalTimetable();
    loadFilters();
  }

  @override
  void dispose() {
    excludedSectionsController.dispose();
    super.dispose();
  }

  // ==========================================================
  // RESPONSE HELPERS
  // ==========================================================

  Map<String, dynamic> asMap(dynamic value) {
    if (value is Map) {
      return Map<String, dynamic>.from(value);
    }

    return {};
  }

  List<Map<String, dynamic>> asMaps(dynamic value) {
    if (value is List) {
      return value
          .whereType<Map>()
          .map((item) => Map<String, dynamic>.from(item))
          .toList();
    }

    return [];
  }

  List<String> asStrings(dynamic value) {
    if (value is List) {
      return value.map((item) => item.toString()).toList();
    }

    return [];
  }

  String display(dynamic value, {String fallback = 'N/A'}) {
    if (value == null || value.toString().trim().isEmpty) {
      return fallback;
    }

    return value.toString();
  }

  int? asInt(dynamic value) {
    return int.tryParse(value.toString());
  }

  String cleanError(Object error) {
    final message = error.toString();

    if (message.startsWith('Exception: ')) {
      return message.substring(11);
    }

    if (message.contains('TimeoutException')) {
      return 'The request timed out. Please try again.';
    }

    if (message.contains('SocketException') ||
        message.contains('ClientException')) {
      return 'Unable to connect to the timetable server.';
    }

    return message;
  }

  // ==========================================================
  // LOAD PERSONAL TIMETABLE
  // ==========================================================

  Future<void> loadPersonalTimetable() async {
    setState(() {
      personalLoading = true;
      personalError = null;
    });

    try {
      final result = await ApiService.getMyTimetable(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      if (!mounted) return;

      setState(() {
        personalData = result;
        personalLoading = false;
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        personalError = cleanError(error);
        personalLoading = false;
      });
    }
  }

  // ==========================================================
  // GROUP FILTER HELPERS
  // ==========================================================

  List<Map<String, dynamic>> get departments {
    return asMaps(filtersData?['departments']);
  }

  Map<String, dynamic> get selectedDepartment {
    for (final department in departments) {
      if (department['department_id'].toString() == departmentId) {
        return department;
      }
    }

    return {};
  }

  List<Map<String, dynamic>> get availableYears {
    return asMaps(selectedDepartment['years']);
  }

  Map<String, dynamic> get selectedYear {
    for (final year in availableYears) {
      if (asInt(year['year_level']) == yearLevel) {
        return year;
      }
    }

    return {};
  }

  List<Map<String, dynamic>> get availableGroups {
    return asMaps(selectedYear['groups']);
  }

  Map<String, dynamic> get selectedGroup {
    for (final group in availableGroups) {
      if (asInt(group['group_number']) == groupNumber) {
        return group;
      }
    }

    return {};
  }

  List<String> get availableSubgroups {
    return asStrings(selectedGroup['subgroups']);
  }

  void normalizeGroupSelection() {
    final departmentIds = departments
        .map((item) => item['department_id'].toString())
        .toList();

    if (!departmentIds.contains(departmentId)) {
      departmentId = departmentIds.isEmpty ? null : departmentIds.first;
    }

    final years = availableYears
        .map((item) => asInt(item['year_level']))
        .whereType<int>()
        .toList();

    if (!years.contains(yearLevel)) {
      yearLevel = years.isEmpty ? null : years.first;
    }

    final groups = availableGroups
        .map((item) => asInt(item['group_number']))
        .whereType<int>()
        .toList();

    if (!groups.contains(groupNumber)) {
      groupNumber = groups.isEmpty ? null : groups.first;
    }

    if (!availableSubgroups.contains(subgroup)) {
      subgroup = availableSubgroups.isEmpty ? null : availableSubgroups.first;
    }
  }

  void clearGroupResult() {
    groupRequestId++;

    groupData = null;
    groupError = null;
    groupLoading = false;
  }

  // ==========================================================
  // LOAD GROUP FILTERS
  // ==========================================================

  Future<void> loadFilters() async {
    setState(() {
      filtersLoading = true;
      filtersError = null;

      clearGroupResult();
    });

    try {
      final result = await ApiService.getTimetableFilters(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      if (!mounted) return;

      final defaults = asMap(result['default_selection']);

      setState(() {
        filtersData = result;

        departmentId = defaults['department_id']?.toString();

        yearLevel = asInt(defaults['year_level']);
        groupNumber = asInt(defaults['group_number']);
        subgroup = defaults['subgroup']?.toString();

        normalizeGroupSelection();

        filtersLoading = false;
      });

      if (departmentId != null &&
          yearLevel != null &&
          groupNumber != null &&
          subgroup != null) {
        await loadGroupTimetable();
      }
    } catch (error) {
      if (!mounted) return;

      setState(() {
        filtersError = cleanError(error);
        filtersLoading = false;
      });
    }
  }

  // ==========================================================
  // LOAD GROUP TIMETABLE
  // ==========================================================

  Future<void> loadGroupTimetable() async {
    if (departmentId == null ||
        yearLevel == null ||
        groupNumber == null ||
        subgroup == null) {
      return;
    }

    final requestId = ++groupRequestId;

    setState(() {
      groupLoading = true;
      groupError = null;
      groupData = null;
    });

    try {
      final result = await ApiService.getGroupTimetable(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
        departmentId: departmentId!,
        yearLevel: yearLevel!,
        groupNumber: groupNumber!,
        subgroup: subgroup!,
      );

      if (!mounted || requestId != groupRequestId) return;

      setState(() {
        groupData = result;
        groupLoading = false;
      });
    } catch (error) {
      if (!mounted || requestId != groupRequestId) return;

      setState(() {
        groupError = cleanError(error);
        groupLoading = false;
      });
    }
  }

  // ==========================================================
  // AI OPTIMIZATION
  // ==========================================================

  void updatePreferences(VoidCallback update) {
    setState(() {
      update();

      optimizationData = null;
      optimizationError = null;
      selectedOptionIndex = 0;
    });
  }

  Future<void> generateTimetable() async {
    if (optimizationLoading) return;

    final excludedSections = excludedSectionsController.text
        .split(RegExp(r'[,\s]+'))
        .map((value) => value.trim())
        .where((value) => value.isNotEmpty)
        .toSet()
        .toList();

    setState(() {
      optimizationLoading = true;
      optimizationError = null;
      optimizationData = null;
      selectedOptionIndex = 0;
    });

    try {
      final result = await ApiService.optimizeTimetable(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
        mode: optimizationMode,
        preferredPeriod: preferredPeriod,
        preferredDaysOff: days.where(preferredDaysOff.contains).toList(),
        density: density,
        targetCredits: optimizationMode == 'recommended_courses'
            ? targetCredits
            : null,
        allowGroupMixing: allowGroupMixing,
        excludedSectionIds: excludedSections,
      );

      if (!mounted) return;

      setState(() {
        optimizationData = result;
        optimizationLoading = false;
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        optimizationError = cleanError(error);
        optimizationLoading = false;
      });
    }
  }

  // ==========================================================
  // MAIN SCREEN
  // ==========================================================

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        backgroundColor: background,
        appBar: AppBar(
          backgroundColor: background,
          foregroundColor: navy,
          elevation: 0,
          title: const Text(
            'Smart Timetable',
            style: TextStyle(fontWeight: FontWeight.w800),
          ),
        ),
        body: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 8, 24, 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Your academic schedule, organized.',
                    style: TextStyle(fontSize: 14, color: Colors.black54),
                  ),
                  const SizedBox(height: 16),
                  Container(
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: const TabBar(
                      labelColor: blue,
                      unselectedLabelColor: Colors.black54,
                      indicatorColor: blue,
                      labelStyle: TextStyle(fontWeight: FontWeight.w700),
                      tabs: [
                        Tab(
                          icon: Icon(Icons.calendar_today),
                          text: 'My Timetable',
                        ),
                        Tab(
                          icon: Icon(Icons.groups_outlined),
                          text: 'All Groups',
                        ),
                        Tab(
                          icon: Icon(Icons.auto_awesome),
                          text: 'AI Recommended',
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: TabBarView(
                children: [
                  buildPersonalTab(),
                  buildGroupsTab(),
                  buildOptimizationTab(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // SHARED UI COMPONENTS
  // ==========================================================

  Widget pageContent(List<Widget> children) {
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(24, 0, 24, 28),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: children,
      ),
    );
  }

  Widget panel(Widget child) {
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE5E8EF)),
      ),
      child: child,
    );
  }

  Widget sectionTitle(String title, {IconData? icon}) {
    return Row(
      children: [
        if (icon != null) ...[
          Icon(icon, color: navy, size: 23),
          const SizedBox(width: 10),
        ],
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              color: navy,
              fontSize: 20,
              fontWeight: FontWeight.w800,
            ),
          ),
        ),
      ],
    );
  }

  Widget loadingState(String message) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const CircularProgressIndicator(color: blue),
            const SizedBox(height: 18),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(color: Colors.black54),
            ),
          ],
        ),
      ),
    );
  }

  Widget errorState(String message, VoidCallback retry) {
    return panel(
      Column(
        children: [
          const Icon(Icons.error_outline, color: Colors.redAccent, size: 38),
          const SizedBox(height: 12),
          Text(message, textAlign: TextAlign.center),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: retry,
            icon: const Icon(Icons.refresh),
            label: const Text('Try again'),
          ),
        ],
      ),
    );
  }

  Widget notice(String message, {bool warning = false}) {
    final color = warning ? const Color(0xFF9A6700) : blue;

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: warning ? const Color(0xFFFFF5DF) : const Color(0xFFEEF3FF),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            warning ? Icons.warning_amber_rounded : Icons.info_outline,
            color: color,
            size: 21,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              message,
              style: TextStyle(color: color, fontSize: 13, height: 1.5),
            ),
          ),
        ],
      ),
    );
  }

  Widget warningsList(dynamic value) {
    final warnings = asMaps(value);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: warnings.map((warning) {
        final courses = asStrings(warning['course_ids']);

        final message = display(warning['message']);

        return notice(
          courses.isEmpty
              ? message
              : '$message\nCourses: ${courses.join(', ')}',
          warning: true,
        );
      }).toList(),
    );
  }

  Widget metricCard(String label, String value, IconData icon, Color color) {
    return Container(
      width: 180,
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: navy, size: 23),
          const SizedBox(height: 12),
          Text(
            value,
            style: const TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w800,
              color: navy,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            label,
            style: const TextStyle(fontSize: 12, color: Colors.black54),
          ),
        ],
      ),
    );
  }

  Widget summaryCards(Map<String, dynamic> summary) {
    return Wrap(
      spacing: 12,
      runSpacing: 12,
      children: [
        metricCard(
          'Courses',
          display(summary['unique_courses']),
          Icons.menu_book_outlined,
          const Color(0xFFE9E4FA),
        ),
        metricCard(
          'Academic credits',
          display(summary['total_credits']),
          Icons.school_outlined,
          const Color(0xFFE2F1FA),
        ),
        metricCard(
          'Weekly sessions',
          display(summary['total_sessions']),
          Icons.calendar_month,
          const Color(0xFFE4F0E8),
        ),
        metricCard(
          'Study days',
          display(summary['active_days']),
          Icons.today_outlined,
          const Color(0xFFFFECDD),
        ),
      ],
    );
  }

  Widget primaryButton({
    required String label,
    required IconData icon,
    required VoidCallback? onPressed,
  }) {
    return ElevatedButton.icon(
      onPressed: onPressed,
      icon: Icon(icon),
      label: Text(label),
      style: ElevatedButton.styleFrom(
        backgroundColor: blue,
        foregroundColor: Colors.white,
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 18),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    );
  }

  // ==========================================================
  // WEEKLY TIMETABLE GRID
  // ==========================================================

  Color courseColor(String courseId) {
    const colors = [
      Color(0xFFE8E6FA),
      Color(0xFFE1F0FA),
      Color(0xFFE3F2E7),
      Color(0xFFFFE9D7),
      Color(0xFFF9E4EE),
      Color(0xFFE2F3F1),
    ];

    final index = courseId.codeUnits.fold<int>(
      0,
      (total, value) => total + value,
    );

    return colors[index % colors.length];
  }

  Widget sessionTile(Map<String, dynamic> session) {
    final courseId = display(session['course_id']);

    final isLab = session['session_type'] == 'Lab';

    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () => showSessionDetails(session),
      child: Container(
        margin: const EdgeInsets.only(bottom: 6),
        padding: const EdgeInsets.all(9),
        decoration: BoxDecoration(
          color: courseColor(courseId),
          borderRadius: BorderRadius.circular(10),
          border: Border(
            left: BorderSide(color: isLab ? green : blue, width: 3),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              courseId,
              style: const TextStyle(
                color: navy,
                fontWeight: FontWeight.w800,
                fontSize: 12,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              display(session['course_name']),
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 6),
            Text(
              '${display(session['session_type'])}'
              ' · G${display(session['group_number'])}',
              style: const TextStyle(fontSize: 11, color: Colors.black54),
            ),
            const SizedBox(height: 3),
            Text(
              'Room ${display(session['room_number'])}',
              style: const TextStyle(fontSize: 11),
            ),
            if (isLab && session['lab_subgroup'] != null)
              Text(
                'Subgroup ${session['lab_subgroup']}',
                style: const TextStyle(fontSize: 11),
              ),
          ],
        ),
      ),
    );
  }

  Widget tableHeader(String text) {
    return Container(
      padding: const EdgeInsets.all(12),
      color: const Color(0xFFEEF1F8),
      child: Text(
        text,
        textAlign: TextAlign.center,
        style: const TextStyle(
          color: navy,
          fontSize: 13,
          fontWeight: FontWeight.w800,
        ),
      ),
    );
  }

  Widget timetableGrid(dynamic rawSessions) {
    final sessions = asMaps(rawSessions);

    if (sessions.isEmpty) {
      return notice('No timetable sessions available.');
    }

    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Weekly timetable', icon: Icons.calendar_view_week),
          const SizedBox(height: 12),
          const Wrap(
            spacing: 18,
            runSpacing: 8,
            children: [
              Text('● Lecture', style: TextStyle(color: blue)),
              Text('● Lab', style: TextStyle(color: green)),
              Text(
                'Select a session for details',
                style: TextStyle(color: Colors.black54, fontSize: 12),
              ),
            ],
          ),
          const SizedBox(height: 16),
          LayoutBuilder(
            builder: (context, constraints) {
              final width = constraints.maxWidth < 1050
                  ? 1050.0
                  : constraints.maxWidth;

              return SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: SizedBox(
                  width: width,
                  child: Table(
                    columnWidths: const {0: FixedColumnWidth(120)},
                    border: TableBorder.all(color: const Color(0xFFE5E8EF)),
                    defaultVerticalAlignment: TableCellVerticalAlignment.top,
                    children: [
                      TableRow(
                        children: [
                          tableHeader('Time'),
                          ...days.map(tableHeader),
                        ],
                      ),
                      for (int period = 1; period <= 4; period++)
                        TableRow(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(12),
                              constraints: const BoxConstraints(minHeight: 125),
                              color: const Color(0xFFF8F9FC),
                              child: Column(
                                children: [
                                  Text(
                                    'Period $period',
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      color: navy,
                                    ),
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    periodTimes[period - 1],
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(fontSize: 11),
                                  ),
                                ],
                              ),
                            ),
                            ...days.map((day) {
                              final matching = sessions
                                  .where(
                                    (session) =>
                                        session['day_of_week'] == day &&
                                        asInt(session['period']) == period,
                                  )
                                  .toList();

                              return Container(
                                constraints: const BoxConstraints(
                                  minHeight: 125,
                                ),
                                padding: const EdgeInsets.all(6),
                                child: matching.isEmpty
                                    ? const Center(
                                        child: Text(
                                          '—',
                                          style: TextStyle(
                                            color: Colors.black26,
                                          ),
                                        ),
                                      )
                                    : Column(
                                        children: matching
                                            .map(sessionTile)
                                            .toList(),
                                      ),
                              );
                            }),
                          ],
                        ),
                    ],
                  ),
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // SESSION DETAILS
  // ==========================================================

  void showSessionDetails(Map<String, dynamic> session) {
    showDialog<void>(
      context: context,
      builder: (dialogContext) {
        final details = <String, String>{
          'Course code': display(session['course_id']),
          'Session': display(session['session_type']),
          'Day': display(session['day_of_week']),
          'Period': display(session['period']),
          'Start time': display(session['start_time']),
          'End time': display(session['end_time']),
          'Building': display(session['building']),
          'Room': display(session['room_number']),
          'Instructor': display(session['instructor_name']),
          'Group': display(session['group_number']),
          'Lab subgroup': display(session['lab_subgroup']),
          'Section ID': display(session['section_id']),
        };

        return AlertDialog(
          title: Text(
            display(session['course_name']),
            style: const TextStyle(color: navy),
          ),
          content: SizedBox(
            width: 430,
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: details.entries.map((entry) {
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SizedBox(
                          width: 115,
                          child: Text(
                            entry.key,
                            style: const TextStyle(color: Colors.black54),
                          ),
                        ),
                        Expanded(
                          child: SelectableText(
                            entry.value,
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                  );
                }).toList(),
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Close'),
            ),
          ],
        );
      },
    );
  }

  // ==========================================================
  // TAB 1: MY TIMETABLE
  // ==========================================================

  Widget buildPersonalTab() {
    if (personalLoading) {
      return loadingState('Loading your timetable...');
    }

    if (personalError != null) {
      return pageContent([errorState(personalError!, loadPersonalTimetable)]);
    }

    final data = personalData ?? {};

    final summary = asMap(data['summary']);
    final profile = asMap(data['profile']);
    final timetable = asMap(data['timetable']);
    final academicSummary = asMap(data['academic_summary']);

    final discrepancies = asMap(data['discrepancies']);

    return pageContent([
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: sectionTitle(
                    'My registered timetable',
                    icon: Icons.calendar_month,
                  ),
                ),
                IconButton(
                  tooltip: 'Refresh timetable',
                  onPressed: loadPersonalTimetable,
                  icon: const Icon(Icons.refresh),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              '${display(timetable['semester'])} · '
              '${display(profile['department'])}',
              style: const TextStyle(color: Colors.black54),
            ),
            const SizedBox(height: 8),
            Text(
              'Year ${display(profile['year_level'])}'
              ' · Group '
              '${display(profile['home_group_number'])}'
              ' · Subgroup '
              '${display(profile['home_lab_subgroup'])}',
            ),
            const SizedBox(height: 20),
            summaryCards(summary),
          ],
        ),
      ),
      notice(
        'This timetable reflects your imported section '
        'registrations. It does not change your academic '
        'enrollments.',
      ),
      if (discrepancies['has_discrepancies'] == true)
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              sectionTitle('Academic enrollment comparison'),
              const SizedBox(height: 12),
              Text(
                'Academic courses: '
                '${display(academicSummary['course_count'])}',
              ),
              Text(
                'Academic credits: '
                '${display(academicSummary['total_credits'])}',
              ),
              const SizedBox(height: 8),
              Text(
                'Imported timetable courses: '
                '${display(summary['unique_courses'])}',
              ),
            ],
          ),
        ),
      warningsList(data['warnings']),
      if (data['conflict_free'] == true && asMaps(data['sessions']).isNotEmpty)
        panel(
          const Row(
            children: [
              Icon(Icons.check_circle_outline, color: green),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'No overlapping sessions detected '
                  'in your imported timetable.',
                  style: TextStyle(color: green, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ),
      timetableGrid(data['sessions']),
    ]);
  }

  // ==========================================================
  // GROUP DROPDOWN COMPONENT
  // ==========================================================

  Widget dropdownField<T>({
    required String label,
    required T? value,
    required List<DropdownMenuItem<T>> items,
    required ValueChanged<T?>? onChanged,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(color: navy, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          decoration: BoxDecoration(
            color: background,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: const Color(0xFFE1E5EC)),
          ),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<T>(
              value: value,
              isExpanded: true,
              items: items,
              onChanged: onChanged,
              borderRadius: BorderRadius.circular(12),
            ),
          ),
        ),
      ],
    );
  }

  // ==========================================================
  // TAB 2: ALL GROUPS
  // ==========================================================

  Widget buildGroupsTab() {
    if (filtersLoading) {
      return loadingState('Loading available departments and groups...');
    }

    if (filtersError != null) {
      return pageContent([errorState(filtersError!, loadFilters)]);
    }

    return pageContent([
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            sectionTitle(
              'Browse published timetables',
              icon: Icons.groups_outlined,
            ),
            const SizedBox(height: 8),
            const Text(
              'Choose a department, academic year, '
              'group and lab subgroup.',
              style: TextStyle(color: Colors.black54),
            ),
            const SizedBox(height: 22),
            Wrap(
              spacing: 16,
              runSpacing: 16,
              children: [
                SizedBox(
                  width: 280,
                  child: dropdownField<String>(
                    label: 'Department',
                    value: departmentId,
                    items: departments.map((department) {
                      return DropdownMenuItem<String>(
                        value: department['department_id'].toString(),
                        child: Text(
                          display(department['department_name']),
                          overflow: TextOverflow.ellipsis,
                        ),
                      );
                    }).toList(),
                    onChanged: (value) {
                      setState(() {
                        departmentId = value;
                        yearLevel = null;
                        groupNumber = null;
                        subgroup = null;

                        clearGroupResult();
                        normalizeGroupSelection();
                      });
                    },
                  ),
                ),
                SizedBox(
                  width: 150,
                  child: dropdownField<int>(
                    label: 'Academic year',
                    value: yearLevel,
                    items: availableYears.map((year) {
                      return DropdownMenuItem<int>(
                        value: asInt(year['year_level']),
                        child: Text('Year ${year['year_level']}'),
                      );
                    }).toList(),
                    onChanged: (value) {
                      setState(() {
                        yearLevel = value;
                        groupNumber = null;
                        subgroup = null;

                        clearGroupResult();
                        normalizeGroupSelection();
                      });
                    },
                  ),
                ),
                SizedBox(
                  width: 150,
                  child: dropdownField<int>(
                    label: 'Group',
                    value: groupNumber,
                    items: availableGroups.map((group) {
                      return DropdownMenuItem<int>(
                        value: asInt(group['group_number']),
                        child: Text('Group ${group['group_number']}'),
                      );
                    }).toList(),
                    onChanged: (value) {
                      setState(() {
                        groupNumber = value;
                        subgroup = null;

                        clearGroupResult();
                        normalizeGroupSelection();
                      });
                    },
                  ),
                ),
                SizedBox(
                  width: 150,
                  child: dropdownField<String>(
                    label: 'Lab subgroup',
                    value: subgroup,
                    items: availableSubgroups.map((value) {
                      return DropdownMenuItem<String>(
                        value: value,
                        child: Text(value),
                      );
                    }).toList(),
                    onChanged: (value) {
                      setState(() {
                        subgroup = value;
                        clearGroupResult();
                      });
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 22),
            primaryButton(
              label: 'View group timetable',
              icon: Icons.calendar_view_week,
              onPressed:
                  groupLoading ||
                      departmentId == null ||
                      yearLevel == null ||
                      groupNumber == null ||
                      subgroup == null
                  ? null
                  : loadGroupTimetable,
            ),
          ],
        ),
      ),
      notice(
        'Published group schedules are for browsing. '
        'The All subgroup view may include alternative '
        'lab sessions and overlapping course choices.',
      ),
      if (groupLoading) loadingState('Loading group timetable...'),
      if (groupError != null) errorState(groupError!, loadGroupTimetable),
      if (groupData != null) ...[
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              sectionTitle(display(selectedDepartment['department_name'])),
              const SizedBox(height: 8),
              Text(
                'Year $yearLevel · Group $groupNumber'
                ' · Subgroup $subgroup',
              ),
              const SizedBox(height: 16),
              summaryCards(asMap(groupData!['summary'])),
            ],
          ),
        ),
        timetableGrid(groupData!['sessions']),
      ],
    ]);
  }

  // ==========================================================
  // OPTIMIZATION MODE SELECTOR
  // ==========================================================

  Widget modeCard({
    required String value,
    required String title,
    required String description,
    required IconData icon,
  }) {
    final selected = optimizationMode == value;

    return InkWell(
      onTap: optimizationLoading
          ? null
          : () => updatePreferences(() {
              optimizationMode = value;
            }),
      borderRadius: BorderRadius.circular(12),
      child: Container(
        width: 340,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: selected ? const Color(0xFFEEF3FF) : Colors.white,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: selected ? blue : const Color(0xFFE1E5EC),
            width: selected ? 1.5 : 1,
          ),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: blue),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      color: navy,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    description,
                    style: const TextStyle(
                      fontSize: 12,
                      color: Colors.black54,
                      height: 1.4,
                    ),
                  ),
                ],
              ),
            ),
            Icon(
              selected
                  ? Icons.radio_button_checked
                  : Icons.radio_button_unchecked,
              color: selected ? blue : Colors.black26,
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================================
  // AI PREFERENCES FORM
  // ==========================================================

  Widget buildPreferences() {
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Personalize your timetable', icon: Icons.auto_awesome),
          const SizedBox(height: 8),
          const Text(
            'Generate personalized schedule options using '
            'available sections and your study preferences.',
            style: TextStyle(color: Colors.black54),
          ),
          const SizedBox(height: 20),

          const Text(
            'Optimization mode',
            style: TextStyle(fontWeight: FontWeight.w700, color: navy),
          ),

          const SizedBox(height: 10),

          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              modeCard(
                value: 'current_courses',
                title: 'Optimize Current Courses',
                description:
                    'Preserve all your current academic '
                    'courses and find better section choices.',
                icon: Icons.menu_book_outlined,
              ),
              modeCard(
                value: 'recommended_courses',
                title: 'Plan Recommended Courses',
                description:
                    'Build an advisory schedule from '
                    'eligible Course Recommender results.',
                icon: Icons.psychology_outlined,
              ),
            ],
          ),

          const SizedBox(height: 24),

          SizedBox(
            width: 300,
            child: dropdownField<String>(
              label: 'Preferred study period',
              value: preferredPeriod,
              items: ['Any', 'Morning', 'Afternoon', 'Evening'].map((period) {
                return DropdownMenuItem<String>(
                  value: period,
                  child: Text(period),
                );
              }).toList(),
              onChanged: optimizationLoading
                  ? null
                  : (value) {
                      if (value == null) return;

                      updatePreferences(() {
                        preferredPeriod = value;
                      });
                    },
            ),
          ),

          const SizedBox(height: 20),

          const Text(
            'Preferred days off',
            style: TextStyle(fontWeight: FontWeight.w700, color: navy),
          ),

          const SizedBox(height: 10),

          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: days.map((day) {
              return FilterChip(
                label: Text(day),
                selected: preferredDaysOff.contains(day),
                selectedColor: const Color(0xFFE2EAFF),
                onSelected: optimizationLoading
                    ? null
                    : (selected) {
                        updatePreferences(() {
                          if (selected) {
                            preferredDaysOff.add(day);
                          } else {
                            preferredDaysOff.remove(day);
                          }
                        });
                      },
              );
            }).toList(),
          ),

          const SizedBox(height: 20),

          const Text(
            'Schedule density',
            style: TextStyle(fontWeight: FontWeight.w700, color: navy),
          ),

          const SizedBox(height: 10),

          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: ['compact', 'balanced', 'spread'].map((value) {
              return ChoiceChip(
                label: Text(value[0].toUpperCase() + value.substring(1)),
                selected: density == value,
                selectedColor: const Color(0xFFE2EAFF),
                onSelected: optimizationLoading
                    ? null
                    : (selected) {
                        if (!selected) return;

                        updatePreferences(() {
                          density = value;
                        });
                      },
              );
            }).toList(),
          ),

          const SizedBox(height: 8),

          Text(
            density == 'compact'
                ? 'Prefer fewer study days.'
                : density == 'spread'
                ? 'Distribute sessions across more days.'
                : 'Balance workload and minimize gaps.',
            style: const TextStyle(fontSize: 12, color: Colors.black54),
          ),

          if (optimizationMode == 'recommended_courses') ...[
            const SizedBox(height: 22),
            Text(
              'Target academic credits: $targetCredits',
              style: const TextStyle(color: navy, fontWeight: FontWeight.w700),
            ),
            SizedBox(
              width: 420,
              child: Slider(
                value: targetCredits.toDouble(),
                min: 1,
                max: 21,
                divisions: 20,
                label: targetCredits.toString(),
                activeColor: blue,
                onChanged: optimizationLoading
                    ? null
                    : (value) {
                        updatePreferences(() {
                          targetCredits = value.round();
                        });
                      },
              ),
            ),
            const Text(
              'This is a planning preference, not an '
              'official registration credit limit.',
              style: TextStyle(fontSize: 12, color: Colors.black54),
            ),
          ],

          const SizedBox(height: 16),

          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text(
              'Allow group mixing',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
            subtitle: const Text(
              'Consider available sections outside '
              'your assigned home group.',
            ),
            value: allowGroupMixing,
            onChanged: optimizationLoading
                ? null
                : (value) {
                    updatePreferences(() {
                      allowGroupMixing = value;
                    });
                  },
          ),

          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: const Text(
              'Advanced preferences',
              style: TextStyle(fontWeight: FontWeight.w600, color: navy),
            ),
            children: [
              TextField(
                controller: excludedSectionsController,
                enabled: !optimizationLoading,
                maxLines: 2,
                onChanged: (_) {
                  updatePreferences(() {});
                },
                decoration: const InputDecoration(
                  labelText: 'Excluded section IDs',
                  hintText: 'Enter section IDs separated by commas',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Excluded sections will never be selected. '
                'You can copy section IDs from session details.',
                style: TextStyle(fontSize: 12, color: Colors.black54),
              ),
            ],
          ),

          const SizedBox(height: 18),

          notice(
            'Study period, days off, density and target '
            'credits are preferences. Mandatory courses, '
            'capacity limits, group restrictions and '
            'conflict prevention are enforced constraints.',
          ),

          primaryButton(
            label: optimizationLoading
                ? 'Generating timetable...'
                : 'Generate AI timetable',
            icon: Icons.auto_awesome,
            onPressed: optimizationLoading ? null : generateTimetable,
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // OPTIMIZATION RESULTS
  // ==========================================================

  Widget buildOptimizationResults() {
    final data = optimizationData;

    if (data == null) {
      return const SizedBox.shrink();
    }

    final options = asMaps(data['options']);

    if (data['success'] != true || options.isEmpty) {
      final infeasible = data['solver_status'] == 'INFEASIBLE';

      final summary = asMap(data['candidate_summary']);

      return panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              Icons.event_busy_outlined,
              color: Colors.orange.shade700,
              size: 40,
            ),
            const SizedBox(height: 12),
            sectionTitle(
              infeasible
                  ? 'No conflict-free timetable available'
                  : 'No verified timetable found',
            ),
            const SizedBox(height: 12),
            Text(display(data['message']), style: const TextStyle(height: 1.5)),
            const SizedBox(height: 16),
            Text(
              'Available sections: '
              '${display(summary['candidate_section_count'])}',
            ),
            Text(
              'Mandatory courses: '
              '${display(summary['mandatory_course_count'])}',
            ),
            const SizedBox(height: 16),
            warningsList(data['warnings']),
            notice(
              infeasible
                  ? 'Review your group restrictions and '
                        'excluded sections, or contact your '
                        'academic advisor if your mandatory '
                        'courses cannot be scheduled together.'
                  : 'You may retry the optimization request.',
              warning: true,
            ),
          ],
        ),
      );
    }

    final safeIndex = selectedOptionIndex < options.length
        ? selectedOptionIndex
        : 0;

    final option = options[safeIndex];

    final metrics = asMap(option['metrics']);
    final validation = asMap(option['validation']);
    final diagnostics = asMap(data['diagnostics']);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              sectionTitle(
                'Your recommended timetables',
                icon: Icons.auto_awesome,
              ),
              const SizedBox(height: 8),
              Text(
                '${options.length} validated options'
                ' · ${display(diagnostics['total_wall_time_ms'])} ms',
                style: const TextStyle(color: Colors.black54),
              ),
              const SizedBox(height: 16),
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: List.generate(options.length, (index) {
                  final item = options[index];

                  final selected = selectedOptionIndex == index;

                  return InkWell(
                    onTap: () {
                      setState(() {
                        selectedOptionIndex = index;
                      });
                    },
                    borderRadius: BorderRadius.circular(12),
                    child: Container(
                      width: 220,
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: selected ? const Color(0xFFEEF3FF) : background,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(
                          color: selected ? blue : const Color(0xFFE1E5EC),
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  'Option ${index + 1}',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    color: blue,
                                  ),
                                ),
                              ),
                              Icon(
                                selected
                                    ? Icons.check_circle
                                    : Icons.radio_button_unchecked,
                                color: blue,
                                size: 18,
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Text(
                            display(item['title']),
                            style: const TextStyle(
                              color: navy,
                              fontSize: 17,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Text(
                            '${display(item['total_credits'])}'
                            ' credits · '
                            '${display(item['active_days'])}'
                            ' days',
                            style: const TextStyle(fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  );
                }),
              ),
            ],
          ),
        ),

        warningsList(data['warnings']),

        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              sectionTitle(display(option['title'])),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  if (validation['passed'] == true)
                    const Chip(
                      avatar: Icon(
                        Icons.verified_outlined,
                        color: green,
                        size: 17,
                      ),
                      label: Text('Validated'),
                    ),
                  if (validation['conflict_free'] == true)
                    const Chip(label: Text('Conflict-free')),
                  if (validation['capacity_safe'] == true)
                    const Chip(label: Text('Capacity-safe')),
                  Chip(
                    label: Text(
                      option['is_optimal'] == true
                          ? 'Optimal solution'
                          : 'Feasible solution',
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 20),
              summaryCards(metrics),
              const SizedBox(height: 12),
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  metricCard(
                    'Weekly teaching',
                    '${display(metrics['total_teaching_hours'])} h',
                    Icons.schedule,
                    const Color(0xFFE9E4FA),
                  ),
                  metricCard(
                    'Idle gap time',
                    '${display(metrics['total_gap_minutes'])} min',
                    Icons.timelapse,
                    const Color(0xFFE4F0E8),
                  ),
                  metricCard(
                    'Maximum daily workload',
                    '${display(metrics['max_daily_hours'])} h',
                    Icons.bar_chart,
                    const Color(0xFFFFECDD),
                  ),
                  metricCard(
                    'Period preference match',
                    '${display(metrics['preference_match_pct'])}%',
                    Icons.track_changes,
                    const Color(0xFFE2F1FA),
                  ),
                  if (metrics['syllabus_fit_pct'] != null)
                    metricCard(
                      'Curriculum rubric match',
                      '${metrics['syllabus_fit_pct']}%',
                      Icons.school_outlined,
                      const Color(0xFFE4F0E8),
                    ),
                ],
              ),
              const SizedBox(height: 18),
              Text(
                'Lectures: ${display(metrics['lectures'])}'
                ' · Labs: ${display(metrics['labs'])}',
              ),
              const SizedBox(height: 8),
              Text(
                'Days off: '
                '${asStrings(metrics['actual_days_off']).isEmpty ? 'None' : asStrings(metrics['actual_days_off']).join(', ')}',
              ),
              if (asStrings(metrics['preferred_days_off_violated'])
                  .isNotEmpty) ...[
                const SizedBox(height: 12),
                notice(
                  'Preferred days off not satisfied: '
                  '${asStrings(metrics['preferred_days_off_violated']).join(', ')}',
                  warning: true,
                ),
              ],
            ],
          ),
        ),

        timetableGrid(option['sessions']),

        notice(
          'These schedules are advisory only. '
          'No academic enrollments or section '
          'registrations have been changed.',
        ),
      ],
    );
  }

  // ==========================================================
  // TAB 3: AI RECOMMENDED
  // ==========================================================

  Widget buildOptimizationTab() {
    return pageContent([
      buildPreferences(),

      if (optimizationLoading)
        loadingState('Finding and validating personalized schedules...'),

      if (optimizationError != null)
        errorState(optimizationError!, generateTimetable),

      if (optimizationData != null) buildOptimizationResults(),
    ]);
  }
}
