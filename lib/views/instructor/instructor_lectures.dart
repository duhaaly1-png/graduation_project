import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../services/api_service.dart';
import 'instructor_announcements.dart' show InstructorAnnouncementApi, AnnouncementRow, uniqueCourses, courseKey, courseLabel;

class InstructorLectures extends StatefulWidget {
  final String accessToken;
  final bool isArabic;
  const InstructorLectures({super.key, required this.accessToken, this.isArabic = false});
  @override
  State<InstructorLectures> createState() => _InstructorLecturesState();
}
class _InstructorLecturesState extends State<InstructorLectures> {
  static const blue = Color(0xFF1E6091);
  final path = TextEditingController();
  late Future<List<AnnouncementRow>> courses = InstructorAnnouncementApi(widget.accessToken).assignments();
  String? selected, message;
  bool busy = false, failed = false;
  String t(String en, String ar) => widget.isArabic ? ar : en;
  @override
  void dispose() { path.dispose(); super.dispose(); }
  Future<void> upload(AnnouncementRow course) async {
    if (busy) return;
    setState(() { busy = true; message = null; failed = false; });
    final client = http.Client();
    try {
      var value = path.text.trim();
      if (value.startsWith('"') && value.endsWith('"') && value.length >= 2) { value = value.substring(1,value.length-1); }
      final file = File(value);
      final name = file.uri.pathSegments.last;
      if (!name.toLowerCase().endsWith('.pdf')) { throw Exception(t('Choose a PDF file.', 'اختر ملف PDF.')); }
      final size = await file.length();
      if (size < 1 || size > 25*1024*1024) { throw Exception(t('PDF must be between 1 byte and 25 MB.', 'الحد الأقصى للملف 25 ميجابايت.')); }
      final bytes = await file.readAsBytes();
      if (bytes.length > 25*1024*1024) { throw Exception(t('PDF exceeds 25 MB.', 'الملف أكبر من 25 ميجابايت.')); }
      final uri = Uri.parse('${ApiService.baseUrl}/instructors/me/lectures/upload').replace(queryParameters: {
        'course_id':course['course_id'].toString(), 'timetable_id':course['timetable_id'].toString(), 'filename':name});
      final req = http.Request('POST', uri)..followRedirects = false;
      req.headers.addAll({'Authorization':'Bearer ${widget.accessToken}', 'Content-Type':'application/pdf', 'Accept':'application/json'});
      req.bodyBytes = bytes;
      final res = await (() async => http.Response.fromStream(await client.send(req)))().timeout(const Duration(seconds: 630));
      final result = jsonDecode(utf8.decode(res.bodyBytes));
      if (res.statusCode != 200 || result is! Map) {
        final detail = result is Map && result['detail'] is String ? result['detail'] : 'HTTP ${res.statusCode}';
        throw Exception(detail);
      }
      if (!mounted) return;
      setState(() { message = result['already_indexed'] == true
        ? t('This PDF was already indexed.', 'تمت فهرسة هذا الملف سابقًا.')
        : t('Lecture indexed successfully: ${result['chunks_indexed']} chunks.', 'تمت فهرسة المحاضرة: ${result['chunks_indexed']} مقطعًا.'); });
    } catch (e) {
      if (mounted) setState(() { failed = true; message = '${t('Upload not confirmed', 'لم يتم تأكيد الرفع')}: $e'; });
    } finally { client.close(); if (mounted) setState(() { busy = false; }); }
  }
  @override
  Widget build(BuildContext context) {
    return Directionality(textDirection: widget.isArabic ? TextDirection.rtl : TextDirection.ltr,
      child: Scaffold(backgroundColor: const Color(0xFFF8FAFC), appBar: AppBar(title: Text(t('Lecture Management','إدارة المحاضرات'))),
        body: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 820), child: FutureBuilder<List<AnnouncementRow>>(
          future: courses, builder: (context,snapshot) {
            if (snapshot.hasError) return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [Text(t('Unable to load assigned courses.','تعذر تحميل المقررات المسندة.')), TextButton(onPressed: ()=>setState(()=>courses=InstructorAnnouncementApi(widget.accessToken).assignments()), child: Text(t('Retry','إعادة المحاولة')))]));
            if (!snapshot.hasData) return const Center(child: CircularProgressIndicator());
            final rows=uniqueCourses(snapshot.data!);
            if (rows.isEmpty) return Center(child: Text(t('No authorized courses.','لا توجد مقررات مسندة.')));
            final chosen=rows.firstWhere((r)=>courseKey(r)==selected, orElse:()=>rows.first);
            return ListView(padding: const EdgeInsets.all(24),children:[
              Card(child: Padding(padding: const EdgeInsets.all(24), child: Column(crossAxisAlignment: CrossAxisAlignment.stretch,children:[
                const Icon(Icons.picture_as_pdf, size:48,color:blue),const SizedBox(height:12),
                Text(t('Add a lecture to the AI knowledge base','إضافة محاضرة إلى قاعدة معرفة الذكاء الاصطناعي'),style:Theme.of(context).textTheme.headlineSmall),
                const SizedBox(height:8),Text(t('PDFs are indexed for the selected course without rebuilding the existing index.','تتم فهرسة الملف للمقرر المحدد دون إعادة بناء الفهرس الحالي.')),
                const SizedBox(height:24), DropdownButtonFormField<String>(initialValue:courseKey(chosen),isExpanded:true,decoration:InputDecoration(labelText:t('Assigned course','المقرر المسند')),items:rows.map((r)=>DropdownMenuItem(value:courseKey(r),child:Text(courseLabel(r),overflow:TextOverflow.ellipsis))).toList(),onChanged:busy?null:(v)=>setState(()=>selected=v)),
                const SizedBox(height:20),TextField(controller:path,enabled:!busy,decoration:InputDecoration(labelText:t('PDF file path','مسار ملف PDF'),helperText:t('Use Windows Explorer → Copy as path. Maximum 25 MB.','انسخ مسار الملف من مستكشف Windows. الحد الأقصى 25 ميجابايت.'),prefixIcon:const Icon(Icons.attach_file))),
                const SizedBox(height:24),FilledButton.icon(onPressed:busy?null:()=>upload(chosen),icon:busy?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.cloud_upload),label:Text(busy?t('Indexing lecture…','جارٍ فهرسة المحاضرة…'):t('Upload and index lecture','رفع وفهرسة المحاضرة'))),
                if (busy) ...[const SizedBox(height:12),Text(t('CPU indexing may take time. Keep the AI server running.','قد تستغرق الفهرسة بعض الوقت. اترك خادم الذكاء الاصطناعي قيد التشغيل.'))],
                if (message!=null) ...[const SizedBox(height:16),SelectableText(message!,style:TextStyle(color:failed?Colors.red.shade800:Colors.green.shade800))],
              ])))
            ]);
          })))));
  }
}
