import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class DashboardTimetable extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const DashboardTimetable({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<DashboardTimetable> createState() =>
      _DashboardTimetableState();
}

class _DashboardTimetableState
    extends State<DashboardTimetable> {
  static const navy = Color(0xFF18191B);

  static const days = [
    'Sunday',
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
  ];

  static const times = [
    '08:30\n10:30',
    '10:45\n12:45',
    '13:00\n15:00',
    '15:15\n17:15',
  ];

  static const colors = [
    Color(0xFFE9E4FA),
    Color(0xFFE2F1FA),
    Color(0xFFE4F0E8),
    Color(0xFFFFE9D7),
    Color(0xFFF9E4EE),
    Color(0xFFE2F3F1),
    Color(0xFFFFF2CC),
    Color(0xFFE0E7FF),
  ];

  bool loading = true;
  String? errorMessage;

  Map<String, dynamic>? timetableData;

  List<Map<String, dynamic>> sessions = [];

  Map<String, Color> courseColors = {};

  @override
  void initState() {
    super.initState();
    loadTimetable();
  }

  Future<void> loadTimetable() async {
    setState(() {
      loading = true;
      errorMessage = null;
    });

    try {
      final response = await ApiService.getMyTimetable(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      if (response['success'] != true) {
        throw Exception('Unable to retrieve timetable.');
      }

      final loadedSessions =
          (response['sessions'] as List<dynamic>? ?? [])
              .map(
                (item) =>
                    Map<String, dynamic>.from(item as Map),
              )
              .toList();

      final courseIds = loadedSessions
          .map((item) => item['course_id'].toString())
          .toSet()
          .toList()
        ..sort();

      final assignedColors = <String, Color>{};

      for (int i = 0; i < courseIds.length; i++) {
        assignedColors[courseIds[i]] =
            colors[i % colors.length];
      }

      if (!mounted) return;

      setState(() {
        timetableData = response;
        sessions = loadedSessions;
        courseColors = assignedColors;
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        errorMessage = error.toString().replaceFirst(
          'Exception: ',
          '',
        );
        loading = false;
      });
    }
  }

  Widget buildSession(Map<String, dynamic> session) {
    final courseId = session['course_id'].toString();

    final isLab = session['session_type'] == 'Lab';

    return InkWell(
      onTap: () => showSessionDetails(session),
      borderRadius: BorderRadius.circular(8),
      child: Container(
        width: double.infinity,
        margin: const EdgeInsets.only(bottom: 4),
        padding: const EdgeInsets.all(8),
        decoration: BoxDecoration(
          color: courseColors[courseId] ?? colors.first,
          borderRadius: BorderRadius.circular(8),
          border: Border(
            left: BorderSide(
              color: isLab
                  ? const Color(0xFF25865A)
                  : const Color(0xFF4169E1),
              width: 3,
            ),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              courseId,
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w800,
                color: navy,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              session['course_name']?.toString() ??
                  'Course',
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w600,
                color: navy,
              ),
            ),
            const SizedBox(height: 5),
            Text(
              '${session['session_type'] ?? ''}',
              style: TextStyle(
                fontSize: 10,
                fontWeight: FontWeight.w600,
                color: isLab
                    ? const Color(0xFF25865A)
                    : const Color(0xFF4169E1),
              ),
            ),
            const SizedBox(height: 3),
            Text(
              '${session['room_number'] ?? 'Room unavailable'}',
              style: const TextStyle(
                fontSize: 10,
                color: Colors.black54,
              ),
            ),
          ],
        ),
      ),
    );
  }

  void showSessionDetails(
    Map<String, dynamic> session,
  ) {
    final details = <String, dynamic>{
      'Course code': session['course_id'],
      'Session type': session['session_type'],
      'Day': session['day_of_week'],
      'Start time': session['start_time'],
      'End time': session['end_time'],
      'Building': session['building'],
      'Room': session['room_number'],
      'Instructor': session['instructor_name'],
      'Group': session['group_number'],
      'Lab subgroup': session['lab_subgroup'],
      'Section ID': session['section_id'],
    };

    showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(
          session['course_name']?.toString() ?? 'Course',
        ),
        content: SizedBox(
          width: 380,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: details.entries.map((entry) {
                return Padding(
                  padding: const EdgeInsets.only(
                    bottom: 12,
                  ),
                  child: Row(
                    crossAxisAlignment:
                        CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: 110,
                        child: Text(
                          entry.key,
                          style: const TextStyle(
                            color: Colors.black54,
                          ),
                        ),
                      ),
                      Expanded(
                        child: SelectableText(
                          entry.value?.toString() ?? 'N/A',
                          style: const TextStyle(
                            fontWeight: FontWeight.w600,
                          ),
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
      ),
    );
  }

  Widget buildGrid() {
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = constraints.maxWidth < 580
            ? 580.0
            : constraints.maxWidth;

        return SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: SizedBox(
            width: width,
            child: Table(
              columnWidths: const {
                0: FixedColumnWidth(53),
              },
              border: TableBorder.all(
                color: const Color(0xFFE9EBEF),
              ),
              defaultVerticalAlignment:
                  TableCellVerticalAlignment.top,
              children: [
                TableRow(
                  decoration: const BoxDecoration(
                    color: Color(0xFFF7F8FA),
                  ),
                  children: [
                    const Padding(
                      padding: EdgeInsets.all(10),
                      child: Text(
                        'Time',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 10,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    ...days.map(
                      (day) => Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: 12,
                        ),
                        child: Text(
                          day.substring(0, 3),
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: navy,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                for (int period = 1; period <= 4; period++)
                  TableRow(
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(
                          vertical: 12,
                        ),
                        constraints: const BoxConstraints(
                          minHeight: 70,
                        ),
                        child: Text(
                          times[period - 1],
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            fontSize: 10,
                            height: 1.6,
                            color: Colors.black54,
                          ),
                        ),
                      ),
                      ...days.map((day) {
                        final matching = sessions.where(
                          (session) =>
                              session['day_of_week'] == day &&
                              session['period'].toString() ==
                                  period.toString(),
                        );

                        return Container(
                          padding: const EdgeInsets.all(4),
                          constraints: const BoxConstraints(
                            minHeight: 70,
                          ),
                          child: matching.isEmpty
                              ? const Padding(
                                  padding: EdgeInsets.all(12),
                                  child: Center(
                                    child: Text(
                                      '—',
                                      style: TextStyle(
                                        color: Colors.black26,
                                      ),
                                    ),
                                  ),
                                )
                              : Column(
                                  crossAxisAlignment:
                                      CrossAxisAlignment.stretch,
                                  children: matching
                                      .map(buildSession)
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
    );
  }

  Widget buildContent() {
    if (loading) {
      return const Padding(
        padding: EdgeInsets.all(40),
        child: Center(
          child: CircularProgressIndicator(),
        ),
      );
    }

    if (errorMessage != null) {
      return Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            const Icon(
              Icons.error_outline,
              color: Colors.redAccent,
            ),
            const SizedBox(height: 10),
            Text(
              errorMessage!,
              textAlign: TextAlign.center,
            ),
            TextButton.icon(
              onPressed: loadTimetable,
              icon: const Icon(Icons.refresh),
              label: const Text('Try again'),
            ),
          ],
        ),
      );
    }

    if (sessions.isEmpty) {
      return const Padding(
        padding: EdgeInsets.all(25),
        child: Center(
          child: Text(
            'No registered timetable sessions available.',
          ),
        ),
      );
    }

    final summary = timetableData?['summary'] as Map? ?? {};
    final warnings =
        timetableData?['warnings'] as List? ?? [];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (warnings.isNotEmpty)
          Container(
            width: double.infinity,
            margin: const EdgeInsets.only(bottom: 12),
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: const Color(0xFFFFF5DF),
              borderRadius: BorderRadius.circular(8),
            ),
            child: const Text(
              'Your timetable has scheduling or enrollment '
              'warnings. Open Smart Timetable for details.',
              style: TextStyle(
                fontSize: 11,
                color: Color(0xFF9A6700),
              ),
            ),
          ),

        const Wrap(
          spacing: 14,
          runSpacing: 6,
          children: [
            Text(
              '● Lecture',
              style: TextStyle(
                color: Color(0xFF4169E1),
                fontSize: 11,
              ),
            ),
            Text(
              '● Lab',
              style: TextStyle(
                color: Color(0xFF25865A),
                fontSize: 11,
              ),
            ),
            Text(
              'Click a course for details',
              style: TextStyle(
                color: Colors.black54,
                fontSize: 11,
              ),
            ),
          ],
        ),

        const SizedBox(height: 14),

        buildGrid(),

        const SizedBox(height: 14),

        Wrap(
          spacing: 12,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              '${summary['unique_courses'] ?? 'N/A'} courses',
              style: const TextStyle(fontSize: 12),
            ),
            Text(
              '${summary['total_credits'] ?? 'N/A'} credits',
              style: const TextStyle(fontSize: 12),
            ),
            Text(
              '${sessions.length} sessions',
              style: const TextStyle(fontSize: 12),
            ),
            if (timetableData?['conflict_free'] == true)
              const Text(
                '✓ Conflict-free',
                style: TextStyle(
                  color: Color(0xFF25865A),
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
          ],
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: const Color(0xFFE5E5E7),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.calendar_month_outlined,
                color: navy,
                size: 21,
              ),
              const SizedBox(width: 10),
              const Expanded(
                child: Text(
                  'Weekly timetable',
                  style: TextStyle(
                    color: navy,
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              IconButton(
                onPressed: loading ? null : loadTimetable,
                tooltip: 'Refresh timetable',
                icon: const Icon(
                  Icons.refresh,
                  size: 19,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          buildContent(),
        ],
      ),
    );
  }
}