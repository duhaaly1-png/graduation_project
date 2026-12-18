import 'student_notification_preferences.dart';

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import '../../services/api_service.dart';
import 'student_announcements.dart';

// Shared by the dashboard bell and notification inbox. No new dependencies.
class StudentNotificationApi {
  static Future<Map<String, dynamic>> request({
    required String studentId,
    required String accessToken,
    String suffix = '',
    String method = 'GET',
    Map<String, String>? query,
  }) async {
    final uri = Uri.parse(
      '${ApiService.baseUrl}/students/${Uri.encodeComponent(studentId)}/notifications$suffix',
    ).replace(queryParameters: query);
    final headers = {
      'Authorization': 'Bearer $accessToken',
      'Accept': 'application/json',
    };
    final http.Response response;
    if (method == 'POST') {
      response = await http
          .post(uri, headers: headers)
          .timeout(const Duration(seconds: 30));
    } else if (method == 'PATCH') {
      response = await http
          .patch(uri, headers: headers)
          .timeout(const Duration(seconds: 30));
    } else {
      response = await http
          .get(uri, headers: headers)
          .timeout(const Duration(seconds: 30));
    }
    if (response.statusCode != 200) {
      throw Exception('Notification request failed (${response.statusCode})');
    }
    final decoded = jsonDecode(utf8.decode(response.bodyBytes));
    if (decoded is! Map<String, dynamic>)
      throw const FormatException('Invalid notification response');
    return decoded;
  }
}

class StudentNotificationCenter extends StatefulWidget {
  final String studentId;
  final String accessToken;
  final bool isArabic;
  final ValueChanged<int> onUnreadChanged;
  const StudentNotificationCenter({
    super.key,
    required this.studentId,
    required this.accessToken,
    required this.isArabic,
    required this.onUnreadChanged,
  });
  @override
  State<StudentNotificationCenter> createState() =>
      _StudentNotificationCenterState();
}

class _StudentNotificationCenterState extends State<StudentNotificationCenter> {
  static const _navy = Color(0xFF202D43);
  static const _blue = Color(0xFF2563EB);
  static const _muted = Color(0xFF64748B);
  static const _line = Color(0xFFE2E7EF);
  static const _limit = 20;
  String _status = 'all', _category = 'all';
  int _offset = 0, _total = 0, _unread = 0, _read = 0, _filtered = 0;
  bool _busy = false, _loaded = false;
  String? _error;
  List<Map<String, dynamic>> _items = [];
  String t(String en, String ar) => widget.isArabic ? ar : en;
  int count(dynamic v) => v is num ? v.toInt() : 0;
  String value(dynamic v) => v?.toString() ?? '';
  String localized(Map<String, dynamic> n, String key) =>
      value(n['${key}_${widget.isArabic ? 'ar' : 'en'}']);
  String category(String c) {
    switch (c) {
      case 'academic':
        return t('Academic insights', 'إرشادات أكاديمية');
      case 'results':
        return t('Results', 'النتائج');
      case 'schedule':
        return t('Timetable', 'الجدول الدراسي');
      case 'recommendation':
        return t('Recommendations', 'التوصيات');
      case 'graduation':
        return t('Graduation', 'التخرج');
      case 'assessment':
        return t('Assessments', 'التقييمات');
      case 'university':
        return t('University', 'الجامعة');
      case 'course':
        return t('Courses', 'المقررات');
      case 'system':
        return t('System', 'النظام');
      default:
        return t('All categories', 'كل الفئات');
    }
  }

  IconData categoryIcon(String c) {
    switch (c) {
      case 'results':
        return Icons.assignment_outlined;
      case 'academic':
        return Icons.insights_outlined;
      case 'schedule':
        return Icons.calendar_today_outlined;
      case 'recommendation':
        return Icons.auto_awesome_outlined;
      case 'graduation':
        return Icons.school_outlined;
      case 'assessment':
        return Icons.fact_check_outlined;
      case 'university':
        return Icons.campaign_outlined;
      case 'course':
        return Icons.menu_book_outlined;
      default:
        return Icons.notifications_outlined;
    }
  }

  String priority(String p) {
    switch (p) {
      case 'urgent':
        return t('Urgent', 'عاجل');
      case 'high':
        return t('High priority', 'أولوية عالية');
      case 'low':
        return t('Low priority', 'أولوية منخفضة');
      default:
        return t('Normal', 'عادي');
    }
  }

  String? targetLabel(String target) {
    switch (target) {
      case 'graduation_progress':
        return t('View Graduation Progress', 'عرض التقدم نحو التخرج');
      case 'course_recommender':
        return t('View Course Recommendations', 'عرض توصيات المقررات');
      case 'smart_timetable':
        return t('Open Smart Timetable', 'فتح الجدول الدراسي الذكي');
      case 'results':
        return t('View My Results', 'عرض نتائجي');
      case 'academic_analytics':
        return t('Open Academic Analytics', 'فتح التحليلات الأكاديمية');
      default:
        return null;
    }
  }

  String timestamp(dynamic v) {
    final dt = DateTime.tryParse(value(v))?.toLocal();
    if (dt == null) return '—';
    String p(int n) => n.toString().padLeft(2, '0');
    return '${p(dt.day)}/${p(dt.month)}/${dt.year} · ${p(dt.hour)}:${p(dt.minute)}';
  }

  Future<Map<String, dynamic>> api({
    String suffix = '',
    String method = 'GET',
    Map<String, String>? query,
  }) => StudentNotificationApi.request(
    studentId: widget.studentId,
    accessToken: widget.accessToken,
    suffix: suffix,
    method: method,
    query: query,
  );
  @override
  void initState() {
    super.initState();
    _load(generate: true);
  }

  void _counts(Map<String, dynamic> data) {
    _total = count(data['total_count']);
    _unread = count(data['unread_count']);
    _read = count(data['read_count']);
    widget.onUnreadChanged(_unread);
  }

  Future<void> _fetch() async {
    final query = {
      'status': _status,
      'limit': '$_limit',
      'offset': '$_offset',
      if (_category != 'all') 'category': _category,
    };
    var data = await api(query: query);
    if (!mounted) return;
    final filtered = count(data['filtered_count']);
    if (_offset > 0 && _offset >= filtered) {
      _offset = filtered == 0 ? 0 : ((filtered - 1) ~/ _limit) * _limit;
      data = await api(query: {...query, 'offset': '$_offset'});
    }
    if (!mounted) return;
    final rows = data['notifications'];
    if (rows is! List) throw const FormatException('Invalid notification list');
    setState(() {
      _counts(data);
      _filtered = count(data['filtered_count']);
      _items = rows.map((e) => Map<String, dynamic>.from(e as Map)).toList();
      _loaded = true;
    });
  }

  Future<void> _load({bool generate = false}) async {
    if (_busy || !mounted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      if (generate) {
        final result = await api(suffix: '/refresh', method: 'POST');
        if (!mounted) return;
        setState(() => _counts(result));
      }
      await _fetch();
    } catch (_) {
      if (mounted)
        setState(
          () => _error = t(
            'Unable to load notifications. Please try again.',
            'تعذر تحميل الإشعارات. يرجى إعادة المحاولة.',
          ),
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _change({
    Map<String, dynamic>? item,
    bool all = false,
    String? target,
  }) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      if (all || (item != null && item['is_read'] != true)) {
        final result = await api(
          suffix: all ? '/read-all' : '/${item!['notification_id']}/read',
          method: all ? 'POST' : 'PATCH',
        );
        if (!mounted) return;
        setState(() => _counts(result));
      }
      if (target != null) {
        if (mounted) Navigator.of(context).pop(target);
        return;
      }
      await _fetch();
    } catch (_) {
      if (mounted)
        setState(
          () => _error = t(
            'Unable to update notifications. Refresh to check the saved status.',
            'تعذر تحديث الإشعارات. أعد التحميل للتحقق من الحالة المحفوظة.',
          ),
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _filter({String? status, String? category}) {
    if (_busy) return;
    setState(() {
      _status = status ?? _status;
      _category = category ?? _category;
      _offset = 0;
      _items = [];
      _loaded = false;
    });
    _load();
  }

  Widget _metric(String label, int number, IconData icon) => Container(
    width: 200,
    padding: const EdgeInsets.all(16),
    decoration: BoxDecoration(
      color: Colors.white,
      border: Border.all(color: _line),
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      children: [
        Icon(icon, color: _blue),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(color: _muted, fontSize: 12)),
              Text(
                _loaded ? '$number' : '—',
                style: const TextStyle(
                  color: _navy,
                  fontSize: 25,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ],
    ),
  );
  Widget _notification(Map<String, dynamic> n) {
    final isRead = n['is_read'] == true;
    final cat = value(n['category']);
    final target = value(n['action_target']);
    final announcementId = target == 'announcements'
        ? int.tryParse(value(n['action_post_id'])) : null;
    final label = announcementId != null && announcementId > 0
        ? t('View announcement', 'عرض الإعلان') : targetLabel(target);
    final p = value(n['priority']);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: isRead ? Colors.white : const Color(0xFFF0F5FF),
        border: const Border(bottom: BorderSide(color: _line)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFE5EDFC),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Icon(categoryIcon(cat), color: _blue),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        localized(n, 'title'),
                        style: TextStyle(
                          color: _navy,
                          fontWeight: isRead
                              ? FontWeight.w600
                              : FontWeight.w800,
                          fontSize: 16,
                        ),
                      ),
                    ),
                    if (!isRead)
                      Container(
                        width: 9,
                        height: 9,
                        decoration: const BoxDecoration(
                          color: _blue,
                          shape: BoxShape.circle,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  localized(n, 'message'),
                  style: const TextStyle(
                    color: _muted,
                    height: 1.45,
                    fontSize: 14,
                  ),
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 12,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      category(cat),
                      style: const TextStyle(
                        color: _blue,
                        fontWeight: FontWeight.w600,
                        fontSize: 12,
                      ),
                    ),
                    Text(
                      timestamp(n['created_at']),
                      textDirection: TextDirection.ltr,
                      style: const TextStyle(color: _muted, fontSize: 12),
                    ),
                    if (p == 'high' || p == 'urgent')
                      Text(
                        priority(p),
                        style: const TextStyle(
                          color: Color(0xFF9A3412),
                          fontWeight: FontWeight.w600,
                          fontSize: 12,
                        ),
                      ),
                    Text(
                      isRead ? t('Read', 'مقروء') : t('Unread', 'غير مقروء'),
                      style: const TextStyle(color: _muted, fontSize: 12),
                    ),
                  ],
                ),
                if (!isRead || label != null) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 12,
                    runSpacing: 4,
                    children: [
                      if (!isRead)
                        TextButton.icon(
                          onPressed: _busy ? null : () => _change(item: n),
                          icon: const Icon(Icons.done, size: 17),
                          label: Text(t('Mark as read', 'تحديد كمقروء')),
                        ),
                      if (label != null)
                        TextButton.icon(
                          onPressed: _busy
                              ? null
                              : () async {
              if (announcementId != null && announcementId > 0) {
                await _change(item: n);
                if (!mounted || _error != null) return;
                await Navigator.of(context).push<void>(MaterialPageRoute<void>(
                  builder: (_) => StudentAnnouncements(
                    studentId: widget.studentId, accessToken: widget.accessToken,
                    isArabic: widget.isArabic, initialPostId: announcementId,
                  ),
                ));
                if (mounted) await _load();
              } else {
                await _change(item: n, target: target);
              }
            },
                          icon: const Icon(Icons.open_in_new, size: 16),
                          label: Text(label),
                        ),
                    ],
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final start = _items.isEmpty ? 0 : _offset + 1;
    final end = _offset + _items.length;
    return Directionality(
      textDirection: widget.isArabic ? TextDirection.rtl : TextDirection.ltr,
      child: Scaffold(
        backgroundColor: const Color(0xFFF4F6F9),
        appBar: AppBar(
          backgroundColor: Colors.white,
          foregroundColor: _navy,
          title: Text(t('Notifications', 'الإشعارات')),
          actions: [
            IconButton(
              tooltip: t('Notification preferences', 'تفضيلات الإشعارات'),
              onPressed: _busy
                  ? null
                  : () async {
                      await Navigator.of(context).push<void>(
                        MaterialPageRoute<void>(
                          builder: (_) => StudentNotificationPreferences(
                            studentId: widget.studentId,
                            accessToken: widget.accessToken,
                            isArabic: widget.isArabic,
                          ),
                        ),
                      );
                      if (mounted) await _load();
                    },
              icon: const Icon(Icons.settings_outlined),
            ),

            IconButton(
              tooltip: t('Refresh notifications', 'تحديث الإشعارات'),
              onPressed: _busy ? null : () => _load(generate: true),
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1100),
            child: ListView(
              padding: const EdgeInsets.all(24),
              children: [
                Text(
                  t('Notification Center', 'مركز الإشعارات'),
                  style: const TextStyle(
                    color: _navy,
                    fontSize: 28,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  t(
                    'Academic updates and personalized guidance in one place.',
                    'التحديثات الأكاديمية والإرشادات الشخصية في مكان واحد.',
                  ),
                  style: const TextStyle(color: _muted),
                ),
                const SizedBox(height: 20),
                Wrap(
                  spacing: 12,
                  runSpacing: 12,
                  children: [
                    _metric(
                      t('Total notifications', 'إجمالي الإشعارات'),
                      _total,
                      Icons.notifications_outlined,
                    ),
                    _metric(
                      t('Unread', 'غير مقروء'),
                      _unread,
                      Icons.mark_email_unread_outlined,
                    ),
                    _metric(t('Read', 'مقروء'), _read, Icons.done_all),
                  ],
                ),
                const SizedBox(height: 20),
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    border: Border.all(color: _line),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Wrap(
                    spacing: 18,
                    runSpacing: 10,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Wrap(
                        spacing: 6,
                        children: ['all', 'unread', 'read']
                            .map(
                              (s) => ChoiceChip(
                                label: Text(
                                  s == 'all'
                                      ? t('All', 'الكل')
                                      : s == 'read'
                                      ? t('Read', 'مقروء')
                                      : t('Unread', 'غير مقروء'),
                                ),
                                selected: _status == s,
                                onSelected: _busy
                                    ? null
                                    : (_) => _filter(status: s),
                              ),
                            )
                            .toList(),
                      ),
                      DropdownButton<String>(
                        value: _category,
                        onChanged: _busy
                            ? null
                            : (v) {
                                if (v != null) _filter(category: v);
                              },
                        items:
                            [
                                  'all',
                                  'academic',
                                  'results',
                                  'schedule',
                                  'recommendation',
                                  'graduation',
                                  'assessment',
                                  'university',
                                  'course',
                                  'system',
                                ]
                                .map(
                                  (c) => DropdownMenuItem(
                                    value: c,
                                    child: Text(category(c)),
                                  ),
                                )
                                .toList(),
                      ),
                      TextButton.icon(
                        onPressed: _busy || !_loaded || _unread == 0
                            ? null
                            : () => _change(all: true),
                        icon: const Icon(Icons.done_all),
                        label: Text(t('Mark all as read', 'تحديد الكل كمقروء')),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (_busy) const LinearProgressIndicator(minHeight: 2),
                if (_error != null)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: Row(
                      children: [
                        const Icon(Icons.info_outline, color: Colors.redAccent),
                        const SizedBox(width: 8),
                        Expanded(child: Text(_error!)),
                        TextButton(
                          onPressed: _busy ? null : () => _load(generate: true),
                          child: Text(t('Retry', 'إعادة المحاولة')),
                        ),
                      ],
                    ),
                  ),
                if (_loaded && _items.isEmpty && !_busy && _error == null)
                  Container(
                    padding: const EdgeInsets.all(40),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      border: Border.all(color: _line),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(
                      children: [
                        const Icon(
                          Icons.notifications_none,
                          size: 46,
                          color: _muted,
                        ),
                        const SizedBox(height: 10),
                        Text(
                          t(
                            'No notifications in this view',
                            'لا توجد إشعارات في هذا العرض',
                          ),
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                      ],
                    ),
                  ),
                if (_items.isNotEmpty)
                  Container(
                    clipBehavior: Clip.antiAlias,
                    decoration: BoxDecoration(
                      color: Colors.white,
                      border: Border.all(color: _line),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(children: _items.map(_notification).toList()),
                  ),
                if (_loaded)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: Wrap(
                      spacing: 12,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          t(
                            'Showing $start–$end of $_filtered',
                            'عرض $start–$end من $_filtered',
                          ),
                          style: const TextStyle(color: _muted),
                        ),
                        OutlinedButton(
                          onPressed: _busy || _offset == 0
                              ? null
                              : () {
                                  _offset -= _limit;
                                  _load();
                                },
                          child: Text(t('Previous', 'السابق')),
                        ),
                        OutlinedButton(
                          onPressed: _busy || end >= _filtered
                              ? null
                              : () {
                                  _offset += _limit;
                                  _load();
                                },
                          child: Text(t('Next', 'التالي')),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 16),
                Text(
                  t(
                    'UniMate · Student Academic Services',
                    'UniMate · الخدمات الأكاديمية للطلاب',
                  ),
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: _muted, fontSize: 12),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
