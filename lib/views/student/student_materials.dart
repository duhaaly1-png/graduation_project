import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../services/api_service.dart';

class StudentMaterials extends StatefulWidget {
  final String accessToken;
  final bool isArabic;
  const StudentMaterials({super.key, required this.accessToken, required this.isArabic});
  @override
  State<StudentMaterials> createState() => _StudentMaterialsState();
}

class _StudentMaterialsState extends State<StudentMaterials> {
  static const blue = Color(0xFF2563EB);
  late Future<List<Map<String, dynamic>>> courses = load('/courses', 'courses');
  Future<List<Map<String, dynamic>>>? materials;
  String? course, busy, message;
  bool failed = false;
  String t(String en, String ar) => widget.isArabic ? ar : en;
  String str(dynamic x) => x?.toString() ?? '';
  Future<http.Response> get(String path) async {
    final client = http.Client();
    try {
      final req = http.Request('GET', Uri.parse('${ApiService.baseUrl}/students/me/materials$path'))..followRedirects = false;
      req.headers['Authorization'] = 'Bearer ${widget.accessToken}';
      final res = await (() async => http.Response.fromStream(await client.send(req)))().timeout(const Duration(seconds: 60));
      if (res.statusCode != 200) {
        if (res.statusCode == 401 || res.statusCode == 403) throw Exception(t('Access denied. Sign in again or verify enrollment.', 'الوصول مرفوض. تحقق من تسجيل الدخول والمقرر.'));
        throw Exception('${t('Library unavailable. Try again.', 'المكتبة غير متاحة. حاول مرة أخرى.')} (${res.statusCode})');
      }
      return res;
    } finally { client.close(); }
  }
  Future<List<Map<String, dynamic>>> load(String path, String key) async {
    final result = jsonDecode(utf8.decode((await get(path)).bodyBytes)) as Map;
    return (result[key] as List).map((r) => Map<String, dynamic>.from(r as Map)).toList();
  }
  void select(String? value) {
    setState(() {
      course = value;
      message = null;
      materials = value == null ? null : load('/${Uri.encodeComponent(value)}', 'materials');
    });
  }
  Future<void> download(Map<String, dynamic> row) async {
    if (busy != null || course == null) return;
    final code = course!, id = str(row['id']);
    setState(() { busy = id; message = null; failed = false; });
    try {
      final res = await get('/${Uri.encodeComponent(code)}/${Uri.encodeComponent(id)}');
      final data = res.bodyBytes;
      if (data.length < 5 || data.length > 25*1024*1024 || ascii.decode(data.take(5).toList(), allowInvalid: true) != '%PDF-' || !(res.headers['content-type'] ?? '').startsWith('application/pdf')) {
        throw Exception(t('Invalid PDF response.', 'استجابة PDF غير صالحة.'));
      }
      final home = Platform.environment['USERPROFILE'] ?? Platform.environment['HOME'];
      if (home == null) throw Exception(t('Downloads folder unavailable.', 'مجلد التنزيلات غير متاح.'));
      final downloads = Directory('$home${Platform.pathSeparator}Downloads');
      if (!await downloads.exists()) throw Exception(t('Downloads folder unavailable.', 'مجلد التنزيلات غير متاح.'));
      // New directory per download: no existing file is overwritten.
      final folder = await downloads.createTemp('UniMate-');
      final name = str(row['filename']).replaceAll(RegExp(r'[<>:"/\\|?*\x00-\x1f]'), '_');
      final file = File('${folder.path}${Platform.pathSeparator}$name');
      await file.writeAsBytes(data, flush: true);
      if (mounted) setState(() { message = '${t('Saved to', 'تم الحفظ في')}: ${file.path}'; });
    } catch (_) {
      if (mounted) setState(() { failed = true; message = t('Download failed. Retry or verify course access.', 'تعذر التنزيل. حاول مرة أخرى أو تحقق من صلاحية المقرر.'); });
    } finally { if (mounted) setState(() => busy = null); }
  }
  Widget retry(VoidCallback fn) => Center(child: Column(mainAxisSize: MainAxisSize.min, children: [Text(t('Unable to load materials.', 'تعذر تحميل المواد.')), TextButton(onPressed: fn, child: Text(t('Retry', 'إعادة المحاولة')))]));
  @override
  Widget build(BuildContext context) => Directionality(
    textDirection: widget.isArabic ? TextDirection.rtl : TextDirection.ltr,
    child: Scaffold(backgroundColor: const Color(0xFFF4F7FC), appBar: AppBar(title: Text(t('Course Materials', 'مواد المقررات'))),
      body: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 880), child: Padding(padding: const EdgeInsets.all(24), child: FutureBuilder<List<Map<String, dynamic>>>(future: courses, builder: (context, cs) {
        if (cs.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
        if (cs.hasError) return retry(() => setState(() { course = null; materials = null; courses = load('/courses', 'courses'); }));
        final rows = cs.data ?? [];
        if (rows.isEmpty) return Center(child: Text(t('No enrolled courses in the published timetable.', 'لا توجد مقررات مسجلة في الجدول المنشور.')));
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Icon(Icons.auto_stories_rounded, size: 42, color: blue),
          const SizedBox(height: 8),
          Text(t('Your lecture library', 'مكتبة المحاضرات'), textAlign: TextAlign.center, style: const TextStyle(fontSize: 25, fontWeight: FontWeight.bold)),
          Text(t('Download indexed PDFs uploaded by instructors.', 'نزّل ملفات المحاضرات التي رفعها المدرسون وتمت فهرستها.'), textAlign: TextAlign.center),
          const SizedBox(height: 20),
          DropdownButtonFormField<String>(value: course, isExpanded: true,
            decoration: InputDecoration(labelText: t('Enrolled course', 'المقرر المسجل'), border: const OutlineInputBorder(), filled: true, fillColor: Colors.white),
            items: rows.map((r) => DropdownMenuItem(value: str(r['course_id']), child: Text('${r['course_id']} — ${r['course_name']}', overflow: TextOverflow.ellipsis))).toList(), onChanged: busy == null ? select : null),
          const SizedBox(height: 12),
          if (message != null) Card(child: Padding(padding: const EdgeInsets.all(14), child: SelectableText(message!, style: TextStyle(color: failed ? Colors.red.shade700 : Colors.green.shade800)))),
          if (course == null) Expanded(child: Center(child: Text(t('Choose a course to see its lectures.', 'اختر مقررًا لعرض محاضراته.'))))
          else Expanded(child: FutureBuilder<List<Map<String, dynamic>>>(future: materials, builder: (context, ms) {
            if (ms.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
            if (ms.hasError) return retry(() => select(course));
            final files = ms.data ?? [];
            if (files.isEmpty) return Center(child: Text(t('No instructor-uploaded lectures yet.', 'لم يتم رفع محاضرات لهذا المقرر بعد.')));
            return ListView(children: [Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [Text('${files.length} ${t('lectures', 'محاضرات')}'), TextButton.icon(onPressed: busy == null ? () => select(course) : null, icon: const Icon(Icons.refresh), label: Text(t('Refresh', 'تحديث')))]),
              for (final r in files) Card(color: Colors.white, child: ListTile(leading: const Icon(Icons.picture_as_pdf, color: Colors.red, size: 32), title: Text(str(r['filename'])), subtitle: Text('${((r['size_bytes'] as num)/1024).toStringAsFixed(1)} KB · ${t('Indexed', 'مفهرس')}'), trailing: busy == str(r['id']) ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2)) : IconButton(tooltip: t('Download', 'تنزيل'), onPressed: busy == null ? () => download(r) : null, icon: const Icon(Icons.download_rounded, color: blue))))]);
          })),
        ]);
      }))))));
}
