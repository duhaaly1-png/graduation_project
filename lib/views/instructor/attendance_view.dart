
import 'package:flutter/material.dart';
import '../../services/api_service.dart';

class AttendanceView extends StatefulWidget {
  final String instructorId;
  final String accessToken;

  const AttendanceView({
    super.key,
    required this.instructorId,
    required this.accessToken,
  });

  @override
  State<AttendanceView> createState() => _AttendanceViewState();
}

class _AttendanceViewState extends State<AttendanceView> {
  List<Map<String, dynamic>> courses = [];
  List<Map<String, dynamic>> students = [];

  Map<String, String> attendanceStatus = {};

  Map<String, dynamic>? selectedCourse;
  DateTime selectedDate = DateTime.now();

  bool isLoadingCourses = true;
  bool isLoadingStudents = false;
  bool isSaving = false;

  @override
  void initState() {
    super.initState();
    loadCourses();
  }

  Future<void> loadCourses() async {
    try {
      final result = await ApiService.getInstructorCourses(
        accessToken: widget.accessToken,
      );

      if (!mounted) return;

      setState(() {
        courses = result;
        isLoadingCourses = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() => isLoadingCourses = false);
      showMessage('Could not load courses: $e');
    }
  }

  Future<void> loadStudents(Map<String, dynamic> course) async {
    setState(() {
      selectedCourse = course;
      students = [];
      attendanceStatus = {};
      isLoadingStudents = true;
    });

    try {
      final result = await ApiService.getSectionStudents(
        accessToken: widget.accessToken,
        sectionId: course['section_id'].toString(),
        courseSiteId: (course['course_site_id'] as num).toInt(),
      );

      if (!mounted) return;

      setState(() {
        students = List<Map<String, dynamic>>.from(
          result['students'] ?? [],
        );
        isLoadingStudents = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() => isLoadingStudents = false);
      showMessage('Could not load students: $e');
    }
  }

  Future<void> selectDate() async {
    final date = await showDatePicker(
      context: context,
      initialDate: selectedDate,
      firstDate: DateTime(2020),
      lastDate: DateTime.now(),
    );

    if (date != null && mounted) {
      setState(() => selectedDate = date);
    }
  }

  Future<void> saveAttendance() async {
    if (selectedCourse == null || students.isEmpty) return;

    if (attendanceStatus.length != students.length) {
      showMessage('Please select attendance for every student.');
      return;
    }

    setState(() => isSaving = true);

    try {
      final attendance = students.map((student) {
        final studentId = student['student_id'].toString();

        return {
          'student_id': studentId,
          'status': attendanceStatus[studentId]!,
        };
      }).toList();

      final dateString =
          '${selectedDate.year.toString().padLeft(4, '0')}-'
          '${selectedDate.month.toString().padLeft(2, '0')}-'
          '${selectedDate.day.toString().padLeft(2, '0')}';

      final result = await ApiService.markAttendance(
        accessToken: widget.accessToken,
        courseSiteId:
            (selectedCourse!['course_site_id'] as num).toInt(),
        sectionId: selectedCourse!['section_id'].toString(),
        sessionDate: dateString,
        attendance: attendance,
      );

      if (!mounted) return;

      showMessage(result['message'] ?? 'Attendance saved successfully!');
    } catch (e) {
      if (!mounted) return;
      showMessage('Failed to save attendance: $e');
    } finally {
      if (mounted) {
        setState(() => isSaving = false);
      }
    }
  }

  void showMessage(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
    );
  }

  @override
  Widget build(BuildContext context) {
    const primaryColor = Color(0xFF1E6091);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance'),
        backgroundColor: primaryColor,
        foregroundColor: Colors.white,
      ),
      body: isLoadingCourses
          ? const Center(child: CircularProgressIndicator())
          : courses.isEmpty
              ? const Center(child: Text('No assigned courses found.'))
              : SingleChildScrollView(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Select Course & Section',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 12),

                      DropdownButtonFormField<Map<String, dynamic>>(
                        isExpanded: true,
                        value: selectedCourse,
                        decoration: const InputDecoration(
                          border: OutlineInputBorder(),
                          labelText: 'Course - Section',
                        ),
                        items: courses.map((course) {
                          return DropdownMenuItem(
                            value: course,
                            child: Text(
                              '${course['course_code']} - '
                              '${course['course_title']} '
                              '(${course['section_id']})',
                              overflow: TextOverflow.ellipsis,
                            ),
                          );
                        }).toList(),
                        onChanged: (course) {
                          if (course != null) loadStudents(course);
                        },
                      ),

                      const SizedBox(height: 20),

                      OutlinedButton.icon(
                        onPressed: selectDate,
                        icon: const Icon(Icons.calendar_today),
                        label: Text(
                          'Session Date: '
                          '${selectedDate.day}/'
                          '${selectedDate.month}/'
                          '${selectedDate.year}',
                        ),
                      ),

                      const SizedBox(height: 24),

                      if (selectedCourse != null) ...[
                        Text(
                          'Students (${students.length})',
                          style: const TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],

                      if (isLoadingStudents)
                        const Center(child: CircularProgressIndicator())
                      else if (selectedCourse != null && students.isEmpty)
                        const Center(child: Text('No students found.'))
                      else
                        ...students.map((student) {
                          final id = student['student_id'].toString();

                          return Card(
                            margin: const EdgeInsets.only(bottom: 10),
                            child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Row(
                                children: [
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          student['student_name'].toString(),
                                          style: const TextStyle(
                                            fontWeight: FontWeight.bold,
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          id,
                                          style: const TextStyle(
                                            color: Colors.grey,
                                            fontSize: 12,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  SizedBox(
                                    width: 125,
                                    child: DropdownButtonFormField<String>(
                                      value: attendanceStatus[id],
                                      isExpanded: true,
                                      decoration: const InputDecoration(
                                        contentPadding:
                                            EdgeInsets.symmetric(
                                          horizontal: 8,
                                          vertical: 4,
                                        ),
                                        border: OutlineInputBorder(),
                                      ),
                                      hint: const Text(
                                        'Select',
                                        style: TextStyle(fontSize: 12),
                                      ),
                                      items: const [
                                        DropdownMenuItem(
                                          value: 'Present',
                                          child: Text('Present'),
                                        ),
                                        DropdownMenuItem(
                                          value: 'Absent',
                                          child: Text('Absent'),
                                        ),
                                      ],
                                      onChanged: (value) {
                                        setState(() {
                                          if (value != null) {
                                            attendanceStatus[id] = value;
                                          }
                                        });
                                      },
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          );
                        }),

                      if (selectedCourse != null &&
                          students.isNotEmpty) ...[
                        const SizedBox(height: 20),
                        SizedBox(
                          width: double.infinity,
                          child: ElevatedButton.icon(
                            onPressed: isSaving ? null : saveAttendance,
                            icon: const Icon(Icons.save),
                            label: Text(
                              isSaving
                                  ? 'Saving...'
                                  : 'Save Attendance',
                            ),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: primaryColor,
                              foregroundColor: Colors.white,
                              padding: const EdgeInsets.all(16),
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
    );
  }
}
