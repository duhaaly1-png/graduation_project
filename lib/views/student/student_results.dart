import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class StudentResults extends StatefulWidget {
  final String studentId;
  final String accessToken;
  final bool isArabic;

  const StudentResults({
    super.key,
    required this.studentId,
    required this.accessToken,
    this.isArabic = false,
  });

  @override
  State<StudentResults> createState() => _StudentResultsState();
}

class _StudentResultsState extends State<StudentResults> {
  static const _navy = Color(0xFF202D43);
  static const _background = Color(0xFFF4F6F9);
  static const _muted = Color(0xFF607087);
  static const _line = Color(0xFFE2E7EF);
  final _horizontal = ScrollController();
  final _vertical = ScrollController();
  final _searchController = TextEditingController();
  Map<String, dynamic>? _data;
  bool _loading = true;
  String? _error;
  String? _year;
  String? _semester;
  String _search = '';
  String _sort = 'course_code';
  bool _ascending = true;
  bool _details = false;

  String t(String en, String ar) => widget.isArabic ? ar : en;
  TextDirection get direction =>
      widget.isArabic ? TextDirection.rtl : TextDirection.ltr;
  Map<String, dynamic> map(dynamic value) =>
      value is Map ? Map<String, dynamic>.from(value) : <String, dynamic>{};
  List<Map<String, dynamic>> maps(dynamic value) => value is List
      ? value.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList()
      : [];
  String str(dynamic value) =>
      value == null || value.toString().trim().isEmpty ? '—' : value.toString();
  String number(dynamic value, {int? decimals}) {
    if (value is! num || !value.isFinite) return '—';
    if (decimals != null) return value.toStringAsFixed(decimals);
    return value == value.roundToDouble()
        ? value.toInt().toString()
        : value.toString();
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _horizontal.dispose();
    _vertical.dispose();
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await ApiService.getStudentResults(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );
      if (!mounted) return;
      final periods = maps(data['periods']);
      final years =
          periods.map((p) => p['academic_year'].toString()).toSet().toList()
            ..sort();
      setState(() {
        _data = data;
        _year = years.contains(_year)
            ? _year
            : (years.isEmpty ? null : years.last);
        final semesters =
            periods
                .where((p) => p['academic_year'].toString() == _year)
                .map((p) => p['semester'].toString())
                .toSet()
                .toList()
              ..sort();
        _semester = semesters.contains(_semester)
            ? _semester
            : (semesters.isEmpty ? null : semesters.first);
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = error.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Directionality(
      textDirection: direction,
      child: Scaffold(
        backgroundColor: _background,
        appBar: AppBar(
          backgroundColor: Colors.white,
          foregroundColor: _navy,
          surfaceTintColor: Colors.transparent,
          elevation: 0,
          scrolledUnderElevation: 0,
          leading: BackButton(onPressed: () => Navigator.of(context).pop()),
          title: Text(
            t('My Results', 'نتائجي'),
            style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700),
          ),
          actions: [
            IconButton(
              tooltip: t('Refresh results', 'تحديث النتائج'),
              onPressed: _loading ? null : _load,
              icon: const Icon(Icons.refresh),
            ),
            const SizedBox(width: 12),
          ],
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
            ? _failure()
            : _content(),
      ),
    );
  }

  Widget _failure() => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.error_outline, size: 42, color: _navy),
          const SizedBox(height: 12),
          Text(
            _error!.contains('401')
                ? t(
                    'Session expired. Please sign in again.',
                    'انتهت الجلسة. يرجى تسجيل الدخول مرة أخرى.',
                  )
                : _error!.contains('403')
                ? t('Access denied.', 'غير مصرح بالوصول.')
                : t(
                    'Unable to load academic results.',
                    'تعذر تحميل النتائج الأكاديمية.',
                  ),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: _load,
            icon: const Icon(Icons.refresh),
            label: Text(t('Retry', 'إعادة المحاولة')),
          ),
        ],
      ),
    ),
  );

  Widget _panel(Widget child) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(20),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: _line),
    ),
    child: child,
  );

  Widget _statusBadge(dynamic status) {
    final provisional = status == 'unverified';
    final invalid = status == 'invalid_score';
    final foreground = provisional
        ? const Color(0xFF81590B)
        : invalid
        ? const Color(0xFF9C3131)
        : _muted;
    final background = provisional
        ? const Color(0xFFFFF3D8)
        : invalid
        ? const Color(0xFFFCEBEC)
        : const Color(0xFFEDF1F6);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        _status(status),
        style: TextStyle(
          color: foreground,
          fontSize: 12,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }

  Widget _summaryMetric(String label, String value, IconData icon) => SizedBox(
    width: 195,
    child: Row(
      children: [
        Icon(icon, color: _muted, size: 21),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(fontSize: 12, color: _muted)),
              const SizedBox(height: 5),
              Text(
                value,
                style: const TextStyle(
                  fontSize: 23,
                  fontWeight: FontWeight.w700,
                  color: _navy,
                ),
              ),
            ],
          ),
        ),
      ],
    ),
  );
  Widget _field(String label, String value) => SizedBox(
    width: 240,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 12, color: Color(0xFF66758C)),
        ),
        const SizedBox(height: 4),
        Text(
          value,
          style: const TextStyle(fontWeight: FontWeight.w600, color: _navy),
        ),
      ],
    ),
  );

  Widget _content() {
    final data = _data ?? <String, dynamic>{};
    final student = map(data['student']);
    final periods = maps(data['periods']);
    final years =
        periods.map((p) => p['academic_year'].toString()).toSet().toList()
          ..sort();
    final semesters =
        periods
            .where((p) => p['academic_year'].toString() == _year)
            .map((p) => p['semester'].toString())
            .toSet()
            .toList()
          ..sort();
    final matching = periods.where(
      (p) =>
          p['academic_year'].toString() == _year &&
          p['semester'].toString() == _semester,
    );
    final period = matching.isEmpty ? <String, dynamic>{} : matching.first;
    final summary = map(period['summary']);
    final all = maps(period['records']);
    final query = _search.trim().toLowerCase();
    final rows = all
        .where(
          (r) => '${r['course_code']} ${r['course_title']}'
              .toLowerCase()
              .contains(query),
        )
        .toList();
    rows.sort((a, b) {
      final x = a[_sort];
      final y = b[_sort];
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      final cmp = x is num && y is num
          ? x.compareTo(y)
          : x.toString().toLowerCase().compareTo(y.toString().toLowerCase());
      return _ascending ? cmp : -cmp;
    });
    return Scrollbar(
      controller: _vertical,
      child: SingleChildScrollView(
        controller: _vertical,
        padding: const EdgeInsets.all(24),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1500),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  t(
                    'Dashboard / Academic Records / My Results',
                    'لوحة التحكم / السجلات الأكاديمية / نتائجي',
                  ),
                  style: const TextStyle(
                    color: Color(0xFF66758C),
                    fontSize: 12,
                  ),
                ),
                const SizedBox(height: 14),
                Text(
                  t('Academic Results', 'النتائج الأكاديمية'),
                  style: const TextStyle(
                    fontSize: 28,
                    fontWeight: FontWeight.w800,
                    color: _navy,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  t(
                    'View your course grades and assessment records by academic period.',
                    'اطلع على درجات مقرراتك وسجلات التقييم حسب الفترة الدراسية.',
                  ),
                  style: const TextStyle(fontSize: 13, color: _muted),
                ),
                const SizedBox(height: 18),
                _panel(
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const CircleAvatar(
                            radius: 24,
                            backgroundColor: Color(0xFFEDF1F7),
                            foregroundColor: _navy,
                            child: Icon(Icons.person_outline),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  t(
                                    'STUDENT ACADEMIC RECORD',
                                    'السجل الأكاديمي للطالب',
                                  ),
                                  style: const TextStyle(
                                    fontSize: 10,
                                    fontWeight: FontWeight.w600,
                                    color: _muted,
                                  ),
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  str(student['full_name']),
                                  style: const TextStyle(
                                    fontSize: 17,
                                    fontWeight: FontWeight.bold,
                                    color: _navy,
                                  ),
                                ),
                                Text(
                                  str(student['student_id']),
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: _muted,
                                  ),
                                  textDirection: TextDirection.ltr,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const Divider(height: 28),
                      Wrap(
                        spacing: 20,
                        runSpacing: 14,
                        children: [
                          _field(
                            t('Faculty', 'الكلية'),
                            str(student['faculty']),
                          ),
                          _field(
                            t('Program / Department', 'البرنامج / القسم'),
                            str(student['department']),
                          ),
                          _field(
                            t('Academic level', 'المستوى الدراسي'),
                            str(student['academic_year']),
                          ),
                          _field(
                            t('Enrollment year', 'سنة الالتحاق'),
                            str(student['enrollment_year']),
                          ),
                          _field(
                            t('Result verification', 'اعتماد النتائج'),
                            _status(data['result_verification']),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 18),
                _panel(
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        alignment: WrapAlignment.spaceBetween,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        spacing: 12,
                        runSpacing: 8,
                        children: [
                          Text(
                            t('Course Grade Records', 'سجل درجات المقررات'),
                            style: const TextStyle(
                              fontSize: 19,
                              fontWeight: FontWeight.bold,
                              color: _navy,
                            ),
                          ),
                          _statusBadge(data['result_verification']),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        t(
                          'Provisional results are recorded scores, not officially finalized grades.',
                          'النتائج المبدئية هي درجات مسجلة وليست نتائج نهائية معتمدة.',
                        ),
                        style: const TextStyle(fontSize: 12, color: _muted),
                      ),
                      const SizedBox(height: 18),
                      Wrap(
                        spacing: 14,
                        runSpacing: 12,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          _filter(
                            t('Academic year', 'العام الأكاديمي'),
                            _year,
                            years,
                            (v) {
                              setState(() {
                                _year = v;
                                final options =
                                    periods
                                        .where(
                                          (p) =>
                                              p['academic_year'].toString() ==
                                              v,
                                        )
                                        .map((p) => p['semester'].toString())
                                        .toSet()
                                        .toList()
                                      ..sort();
                                _semester = options.isEmpty
                                    ? null
                                    : options.first;
                              });
                            },
                          ),
                          _filter(
                            t('Semester', 'الفصل الدراسي'),
                            _semester,
                            semesters,
                            (v) => setState(() => _semester = v),
                          ),
                          SizedBox(
                            width: 280,
                            child: TextField(
                              controller: _searchController,
                              onChanged: (v) => setState(() => _search = v),
                              decoration: InputDecoration(
                                labelText: t(
                                  'Search course name or code',
                                  'بحث باسم أو رمز المقرر',
                                ),
                                prefixIcon: const Icon(Icons.search, size: 20),
                                border: const OutlineInputBorder(),
                                isDense: true,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        controlAffinity: ListTileControlAffinity.leading,
                        dense: true,
                        value: _details,
                        onChanged: (v) => setState(() {
                          _details = v ?? false;
                          if (!_details &&
                              [
                                'quizzes',
                                'assignments',
                                'midterm',
                                'final_exam',
                              ].contains(_sort)) {
                            _sort = 'course_code';
                            _ascending = true;
                          }
                        }),
                        title: Text(
                          t(
                            'Show assessment breakdown',
                            'عرض تفاصيل درجات التقييم',
                          ),
                        ),
                      ),
                      const SizedBox(height: 8),
                      if (rows.isEmpty)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 30),
                          child: Center(
                            child: Text(
                              all.isEmpty
                                  ? t(
                                      'No academic records for this period.',
                                      'لا توجد سجلات أكاديمية لهذه الفترة.',
                                    )
                                  : t(
                                      'No matching courses.',
                                      'لا توجد مقررات مطابقة.',
                                    ),
                            ),
                          ),
                        )
                      else
                        _table(rows),
                      const SizedBox(height: 8),
                      Text(
                        t(
                          'Showing ${rows.length} of ${all.length} records',
                          'عرض ${rows.length} من ${all.length} سجلات',
                        ),
                        style: const TextStyle(color: _muted, fontSize: 12),
                      ),
                      const Divider(height: 30),
                      Text(
                        t(
                          'Selected period summary (all records)',
                          'ملخص الفترة المحددة (جميع السجلات)',
                        ),
                        style: const TextStyle(
                          fontWeight: FontWeight.bold,
                          color: _navy,
                        ),
                      ),
                      const SizedBox(height: 12),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(18),
                        decoration: BoxDecoration(
                          color: const Color(0xFFF3F6FA),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: _line),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Wrap(
                              spacing: 20,
                              runSpacing: 16,
                              children: [
                                _summaryMetric(
                                  t('Credit hours', 'الساعات المعتمدة'),
                                  number(summary['total_credit_hours']),
                                  Icons.school_outlined,
                                ),
                                _summaryMetric(
                                  t('Average score', 'متوسط الدرجات'),
                                  summary['average_recorded_score'] == null
                                      ? '—'
                                      : '${number(summary['average_recorded_score'], decimals: 2)}%',
                                  Icons.assessment_outlined,
                                ),
                                _summaryMetric(
                                  t('Estimated GPA / 4', 'المعدل التقديري / 4'),
                                  number(summary['estimated_gpa'], decimals: 2),
                                  Icons.calculate_outlined,
                                ),
                              ],
                            ),
                            const Divider(height: 28),
                            Wrap(
                              spacing: 20,
                              runSpacing: 12,
                              children: [
                                _field(
                                  t('Scored courses', 'المقررات ذات الدرجات'),
                                  number(summary['scored_course_count']),
                                ),
                                _field(
                                  t(
                                    'GPA eligible credits',
                                    'الساعات الداخلة في حساب المعدل',
                                  ),
                                  number(summary['gpa_eligible_credit_hours']),
                                ),
                                _field(
                                  t(
                                    'Official cumulative GPA',
                                    'المعدل التراكمي الرسمي',
                                  ),
                                  data['official_cumulative_gpa'] == null
                                      ? t('Not available', 'غير متاح')
                                      : number(
                                          data['official_cumulative_gpa'],
                                          decimals: 2,
                                        ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Icon(
                            Icons.info_outline,
                            color: Color(0xFF946200),
                            size: 19,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              t(
                                '* Estimated grades and grade points. Recorded scores are not official finalized results. A dash means data is unavailable, not zero.',
                                '* التقديرات والنقاط تقديرية. الدرجات المسجلة ليست نتائج نهائية معتمدة. تشير الشرطة إلى عدم توفر البيانات وليس إلى صفر.',
                              ),
                              style: const TextStyle(
                                color: Color(0xFF946200),
                                fontSize: 12,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
                Center(
                  child: Text(
                    t(
                      'UniMate · Student Academic Records',
                      'UniMate · السجلات الأكاديمية للطالب',
                    ),
                    style: const TextStyle(
                      color: Color(0xFF66758C),
                      fontSize: 12,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _filter(
    String label,
    String? value,
    List<String> options,
    ValueChanged<String?> onChanged,
  ) => SizedBox(
    width: 190,
    child: InputDecorator(
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
        isDense: true,
      ),
      child: DropdownButtonHideUnderline(
        child: DropdownButton<String>(
          isExpanded: true,
          isDense: true,
          value: options.contains(value) ? value : null,
          hint: const Text('—'),
          items: options
              .map(
                (v) => DropdownMenuItem(
                  value: v,
                  child: Text(v == 'Fall' ? t('Fall', 'الخريف') : v),
                ),
              )
              .toList(),
          onChanged: options.isEmpty ? null : onChanged,
        ),
      ),
    ),
  );

  String _status(dynamic status) => switch (status) {
    'unverified' => t('Provisional', 'مبدئية'),
    'unavailable' => t('Not available', 'غير متاحة'),
    'invalid_score' => t('Invalid score', 'درجة غير صالحة'),
    _ => str(status),
  };

  Widget _table(List<Map<String, dynamic>> rows) {
    final columns = <(String, String, bool)>[
      ('course_code', t('Course code', 'رمز المقرر'), false),
      ('course_title', t('Course title', 'اسم المقرر'), false),
      ('credit_hours', t('Credits', 'الساعات'), true),
      if (_details) ...[
        ('quizzes', t('Quizzes', 'اختبارات'), true),
        ('assignments', t('Assignments', 'تكليفات'), true),
        ('midterm', t('Midterm', 'منتصف الفصل'), true),
        ('final_exam', t('Final exam', 'النهائي'), true),
      ],
      ('recorded_total_score', t('Score / 100', 'الدرجة / 100'), true),
      ('estimated_letter_grade', t('Grade*', 'التقدير*'), false),
      ('estimated_grade_points', t('Points*', 'النقاط*'), true),
      ('result_status', t('Status', 'الحالة'), false),
    ];
    final sortIndex = columns.indexWhere((c) => c.$1 == _sort);
    return LayoutBuilder(
      builder: (context, constraints) => Scrollbar(
        controller: _horizontal,
        thumbVisibility: true,
        notificationPredicate: (n) => n.metrics.axis == Axis.horizontal,
        child: SingleChildScrollView(
          controller: _horizontal,
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.only(bottom: 12),
          child: ConstrainedBox(
            constraints: BoxConstraints(minWidth: constraints.maxWidth),
            child: Theme(
              data: Theme.of(context).copyWith(dividerColor: _line),
              child: DataTable(
                headingRowColor: const WidgetStatePropertyAll(
                  Color(0xFFE8EDF5),
                ),
                headingTextStyle: const TextStyle(
                  color: _navy,
                  fontWeight: FontWeight.w700,
                  fontSize: 12,
                ),
                headingRowHeight: 48,
                dividerThickness: 0.6,
                sortColumnIndex: sortIndex < 0 ? null : sortIndex,
                sortAscending: _ascending,
                columnSpacing: 18,
                horizontalMargin: 14,
                dataRowMinHeight: 48,
                dataRowMaxHeight: 64,
                columns: columns
                    .map(
                      (c) => DataColumn(
                        numeric: c.$3,
                        label: Text(c.$2),
                        onSort: (_, ascending) => setState(() {
                          _sort = c.$1;
                          _ascending = ascending;
                        }),
                      ),
                    )
                    .toList(),
                rows: List.generate(rows.length, (i) {
                  final row = rows[i];
                  return DataRow(
                    color: WidgetStatePropertyAll(
                      i.isEven ? Colors.white : const Color(0xFFF5F7FA),
                    ),
                    cells: columns.map((c) {
                      final value = row[c.$1];
                      final display = c.$1 == 'result_status'
                          ? _status(value)
                          : c.$1 == 'estimated_grade_points'
                          ? number(value, decimals: 3)
                          : c.$1 == 'recorded_total_score'
                          ? number(value, decimals: 2)
                          : c.$3
                          ? number(value)
                          : str(value);
                      return DataCell(
                        c.$1 == 'result_status'
                            ? _statusBadge(value)
                            : c.$1 == 'course_title'
                            ? SizedBox(
                                width: 270,
                                child: Text(
                                  display,
                                  maxLines: 3,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 13,
                                    fontWeight: FontWeight.w600,
                                    color: _navy,
                                  ),
                                ),
                              )
                            : Text(
                                display,
                                textDirection:
                                    c.$1 == 'course_code' ||
                                        c.$3 ||
                                        c.$1 == 'estimated_letter_grade'
                                    ? TextDirection.ltr
                                    : direction,
                                style: TextStyle(
                                  fontSize: 13,
                                  color: _navy,
                                  fontWeight: c.$1 == 'estimated_letter_grade'
                                      ? FontWeight.w700
                                      : FontWeight.normal,
                                ),
                              ),
                      );
                    }).toList(),
                  );
                }),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
