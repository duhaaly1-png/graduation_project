import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import '../../services/api_service.dart';

// A6: no new packages. All data and authorization remain on the existing API.
class AnnouncementRequestError implements Exception {
  final int status;
  const AnnouncementRequestError(this.status);
}

class StudentAnnouncementApi {
  final String accessToken;
  const StudentAnnouncementApi(this.accessToken);

  Future<http.Response> _request(String suffix, {String method = 'GET',
    Map<String, String>? query, Map<String, dynamic>? body}) async {
    final base = ApiService.baseUrl.replaceFirst(RegExp(r'/+$'), '');
    final uri = Uri.parse('$base/students/me/announcements$suffix')
        .replace(queryParameters: query);
    final client = http.Client();
    try {
      final request = http.Request(method, uri)..followRedirects = false;
      request.headers.addAll({'Authorization': 'Bearer $accessToken',
        'Accept': 'application/json, application/pdf, image/png, image/jpeg'});
      if (body != null) {
        request.headers['Content-Type'] = 'application/json';
        request.body = jsonEncode(body);
      }
      final response = await http.Response.fromStream(
        await client.send(request).timeout(const Duration(seconds: 30)),
      ).timeout(const Duration(seconds: 45));
      if (response.statusCode != 200) {
        throw AnnouncementRequestError(response.statusCode);
      }
      return response;
    } finally { client.close(); }
  }

  Map<String, dynamic> _object(http.Response response) {
    final data = jsonDecode(utf8.decode(response.bodyBytes));
    if (data is! Map<String, dynamic>) throw const FormatException('Invalid object');
    return data;
  }

  Future<List<Map<String, dynamic>>> feed(Map<String, String> query) async {
    final data = _object(await _request('', query: query));
    final rows = data['posts'];
    if (rows is! List) throw const FormatException('Invalid posts');
    return rows.map((r) => Map<String, dynamic>.from(r as Map)).toList();
  }
  Future<Map<String, dynamic>> detail(int id) async => _object(await _request('/$id'));
  Future<Map<String, dynamic>> interact(int id, String kind, bool enabled) async =>
    _object(await _request('/$id/interactions/$kind', method: 'PATCH', body: {'enabled': enabled}));
  Future<Uint8List> attachment(int postId, int attachmentId) async {
    final response = await _request('/$postId/attachments/$attachmentId/download');
    final mime = (response.headers['content-type'] ?? '').split(';').first.trim().toLowerCase();
    if (!['application/pdf', 'image/png', 'image/jpeg'].contains(mime) ||
        response.bodyBytes.isEmpty || response.bodyBytes.length > 10485760) {
      throw const FormatException('Invalid attachment');
    }
    return response.bodyBytes;
  }
}

class StudentAnnouncements extends StatefulWidget {
  final String studentId;
  final String accessToken;
  final bool isArabic;
  final int? initialPostId;
  const StudentAnnouncements({super.key, required this.studentId, required this.accessToken,
    required this.isArabic, this.initialPostId});
  @override
  State<StudentAnnouncements> createState() => _StudentAnnouncementsState();
}

class _StudentAnnouncementsState extends State<StudentAnnouncements> {
  static const navy = Color(0xFF202D43);
  static const blue = Color(0xFF2563EB);
  static const muted = Color(0xFF64748B);
  static const line = Color(0xFFE2E7EF);
  static const limit = 20;
  final _searchController = TextEditingController();
  final _courseController = TextEditingController();
  late final StudentAnnouncementApi _api;
  final Map<String, String> _courses = {};
  List<Map<String, dynamic>> _posts = [];
  int _offset = 0;
  bool _more = false, _busy = false, _loaded = false;
  String _filter = 'all', _search = '', _course = '';
  String? _error;
  int? _detailId;

  String t(String en, String ar) => widget.isArabic ? ar : en;
  String value(dynamic v) => v?.toString() ?? '';
  int id(dynamic v) => int.tryParse(value(v)) ?? 0;
  @override
  void initState() {
    super.initState();
    _api = StudentAnnouncementApi(widget.accessToken);
    _detailId = widget.initialPostId;
    if (_detailId == null) _loadCourses();
    _load();
  }
  @override
  void dispose() {
    _searchController.dispose(); _courseController.dispose(); super.dispose();
  }
  Future<void> _loadCourses() async {
    // Optional convenience: the backend feed is still the only authority on visibility.
    try {
      final rows = await ApiService.getEnrolledCourses(studentId: widget.studentId,
        accessToken: widget.accessToken);
      if (!mounted) return;
      setState(() {
        for (final c in rows) {
          final code = value(c['course_id']);
          if (code.isNotEmpty) _courses[code] = value(c['course_name']);
        }
      });
    } catch (_) { /* Exact course-code search remains available. */ }
  }
  String _errorText(Object e) {
    if (e is AnnouncementRequestError) {
      if (e.status == 401) return t('Your session has expired. Sign in again.', 'انتهت جلستك. سجل الدخول مرة أخرى.');
      if (e.status == 403 || e.status == 404) return t('This announcement or attachment is no longer available to you.', 'هذا الإعلان أو المرفق لم يعد متاحًا لك.');
    }
    return t('Unable to complete the request. Please try again.', 'تعذر إكمال الطلب. يرجى المحاولة مرة أخرى.');
  }
  Future<void> _load({int? offset}) async {
    if (_busy || !mounted) return;
    setState(() { _busy = true; _error = null; });
    try {
      final desired = offset ?? _offset;
      final List<Map<String, dynamic>> posts;
      if (_detailId != null) {
        posts = [await _api.detail(_detailId!)];
      } else {
        posts = await _api.feed({'limit': '$limit', 'offset': '$desired',
          if (_course.isNotEmpty) 'course_id': _course,
          if (_search.isNotEmpty) 'search': _search,
          if (_filter == 'important') 'important': 'true',
          if (_filter == 'saved') 'saved': 'true',
          if (_filter == 'unread') 'unread': 'true'});
      }
      if (!mounted) return;
      setState(() {
        _offset = desired; _posts = posts; _more = _detailId == null && posts.length == limit;
        for (final p in posts) {
          final code = value(p['course_id']);
          if (code.isNotEmpty) _courses[code] = value(p['course_name']);
        }
        _loaded = true;
      });
    } catch (e) {
      if (mounted) setState(() { _posts = []; _loaded = false; _more = false; _error = _errorText(e); });
    } finally { if (mounted) setState(() => _busy = false); }
  }
  void _apply({String? filter, String? course}) {
    if (_busy) return;
    setState(() {
      _filter = filter ?? _filter;
      _search = _searchController.text.trim();
      _course = course ?? _courseController.text.trim();
      _offset = 0; _posts = []; _loaded = false;
    });
    _load(offset: 0);
  }
  Future<void> _interact(Map<String, dynamic> post, String kind) async {
    if (_busy || !mounted) return;
    final pid = id(post['post_id']);
    if (pid <= 0) return;
    setState(() { _busy = true; _error = null; });
    try {
      final result = await _api.interact(pid, kind, post['is_$kind'] != true);
      if (!mounted) return;
      setState(() {
        if ((_filter == 'saved' && result['is_saved'] != true) ||
            (_filter == 'unread' && result['is_read'] == true)) {
          _posts = _posts.where((p) => id(p['post_id']) != pid).toList();
        } else {
          _posts = _posts.map((p) => id(p['post_id']) == pid ? result : p).toList();
        }
      });
      // Re-fetch filtered page after a removal, avoiding skipped offset rows.
      if (_detailId == null && ((_filter == 'saved' && kind == 'saved') ||
          (_filter == 'unread' && kind == 'read'))) {
        setState(() => _busy = false);
        await _load(offset: 0);
      }
    } catch (e) {
      if (mounted) setState(() {
        _error = _errorText(e);
        if (e is AnnouncementRequestError && [401,403,404].contains(e.status)) {
          _posts = _posts.where((p) => id(p['post_id']) != pid).toList();
        }
      });
    } finally { if (mounted) setState(() => _busy = false); }
  }
  String _timestamp(dynamic v) {
    final dt = DateTime.tryParse(value(v))?.toLocal();
    if (dt == null) return '';
    String pad(int n) => '$n'.padLeft(2, '0');
    return '${pad(dt.day)}/${pad(dt.month)}/${dt.year} · ${pad(dt.hour)}:${pad(dt.minute)}';
  }
  String _size(dynamic v) {
    final n = int.tryParse(value(v));
    if (n == null) return '';
    return n >= 1048576 ? '${(n / 1048576).toStringAsFixed(1)} MB' : '${(n / 1024).toStringAsFixed(1)} KB';
  }
  void _message(String message) {
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }
  Future<void> _link(int pid, Map<String, dynamic> a) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      // Re-check access before revealing the URL. Never send the JWT to the link host.
      final fresh = await _api.detail(pid);
      final list = fresh['attachments'];
      if (list is! List) throw const FormatException('Missing attachments');
      final matches = list.whereType<Map>().where((row) => row['attachment_id'] == a['attachment_id']);
      if (matches.isEmpty) throw const AnnouncementRequestError(404);
      final uri = Uri.tryParse(value(matches.first['external_url']));
      if (uri == null || uri.scheme != 'https' || uri.host.isEmpty || uri.userInfo.isNotEmpty) {
        throw const FormatException('Unsafe link');
      }
      if (!mounted) return;
      // Copy instead of launching arbitrary instructor-supplied URLs via a shell.
      await Clipboard.setData(ClipboardData(text: uri.toString()));
      _message(t('HTTPS link copied. Open it in your browser.', 'تم نسخ الرابط. افتحه في المتصفح.'));
    } catch (e) { _message(_errorText(e)); }
    finally { if (mounted) setState(() => _busy = false); }
  }
  Future<void> _attachment(int pid, Map<String, dynamic> a, {bool preview = false}) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      final aid = id(a['attachment_id']);
      if (aid <= 0) throw const FormatException('Invalid attachment id');
      final bytes = await _api.attachment(pid, aid);
      if (!mounted) return;
      if (preview) {
        await showDialog<void>(context: context, builder: (ctx) => Dialog(
          child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 850, maxHeight: 650),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              ListTile(title: Text(value(a['file_name'])), trailing: IconButton(
                onPressed: () => Navigator.of(ctx).pop(), icon: const Icon(Icons.close))),
              Flexible(child: InteractiveViewer(child: Image.memory(bytes, fit: BoxFit.contain,
                errorBuilder: (_, __, ___) => Padding(padding: const EdgeInsets.all(24), child: Text(t('Image preview unavailable','معاينة الصورة غير متاحة')))))),
            ]))));
      } else {
        // Windows desktop: unique temp directory under Downloads/UniMate prevents overwriting.
        final home = Platform.environment['USERPROFILE'] ?? Platform.environment['HOME'];
        if (home == null || home.isEmpty) throw const FileSystemException('No home directory');
        final sep = Platform.pathSeparator;
        final dir = Directory('$home${sep}Downloads${sep}UniMate');
        await dir.create(recursive: true);
        final sub = await dir.createTemp('announcement_');
        final mime = value(a['mime_type']);
        final ext = mime == 'image/png' ? 'png' : mime == 'image/jpeg' ? 'jpg' : 'pdf';
        var name = value(a['file_name']).replaceAll(RegExp(r'[^a-zA-Z0-9_\-\u0600-\u06ff]'), '_');
        if (name.length > 80) name = name.substring(0, 80);
        // Prefix avoids Windows reserved device names. Extension is allow-listed.
        final file = File('${sub.path}${sep}attachment_${aid}_$name.$ext');
        await file.writeAsBytes(bytes, flush: true);
        if (!mounted) return;
        await showDialog<void>(context: context, builder: (ctx) => AlertDialog(
          title: Text(t('Attachment downloaded', 'تم تنزيل المرفق')),
          content: SelectableText(file.path), actions: [
            TextButton(onPressed: () async { await Clipboard.setData(ClipboardData(text: file.path)); }, child: Text(t('Copy path','نسخ المسار'))),
            TextButton(onPressed: () => Navigator.of(ctx).pop(), child: Text(t('Done','تم'))),
          ]));
      }
    } catch (e) { _message(_errorText(e)); }
    finally { if (mounted) setState(() => _busy = false); }
  }

  Widget _attachmentTile(int pid, Map<String, dynamic> a) {
    final type = value(a['attachment_type']);
    final isLink = type == 'link';
    final isImage = type == 'image';
    return Container(margin: const EdgeInsets.only(top: 8), decoration: BoxDecoration(
      color: const Color(0xFFF5F7FA), borderRadius: BorderRadius.circular(10), border: Border.all(color: line)),
      child: ListTile(leading: Icon(isLink ? Icons.link : isImage ? Icons.image_outlined : Icons.picture_as_pdf_outlined,
        color: isLink || isImage ? blue : const Color(0xFFB94D53)),
        title: Text(value(a['file_name']), maxLines: 2, overflow: TextOverflow.ellipsis),
        subtitle: Text(isLink ? t('HTTPS link','رابط آمن') : '${isImage ? t('Image','صورة') : 'PDF'} · ${_size(a['size_bytes'])}'),
        onTap: _busy ? null : () => isLink ? _link(pid,a) : _attachment(pid,a,preview:isImage),
        trailing: IconButton(tooltip: isLink ? t('Copy link','نسخ الرابط') : t('Download','تنزيل'),
          onPressed: _busy ? null : () => isLink ? _link(pid,a) : _attachment(pid,a),
          icon: Icon(isLink ? Icons.copy : Icons.download_outlined, color: blue))));
  }
  Widget _tag(IconData icon, String text, Color color) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9,vertical: 5),
    decoration: BoxDecoration(color: color.withAlpha(18), borderRadius: BorderRadius.circular(7)),
    child: Row(mainAxisSize: MainAxisSize.min,children: [Icon(icon,size: 15,color: color),
      const SizedBox(width: 5),Text(text,style: TextStyle(color: color,fontSize: 12,fontWeight: FontWeight.w600))]));
  Widget _action(Map<String,dynamic> post,String kind,IconData off,IconData on,String no,String yes) {
    final active = post['is_$kind'] == true;
    return TextButton.icon(onPressed: _busy ? null : () => _interact(post,kind),
      icon: Icon(active ? on : off,size: 19), label: Text(active ? yes : no),
      style: TextButton.styleFrom(foregroundColor: active ? blue : muted));
  }
  Widget _post(Map<String,dynamic> p) {
    final pid = id(p['post_id']);
    final a = p['attachments'];
    return Card(key: ValueKey(pid), color: Colors.white, elevation: 0,
      margin: const EdgeInsets.only(bottom: 16), shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16), side: const BorderSide(color: line)),
      child: Padding(padding: const EdgeInsets.all(20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [const CircleAvatar(radius: 23, backgroundColor: Color(0xFFE5EDFC), child: Icon(Icons.person_outline,color: navy)),
          const SizedBox(width: 12), Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(value(p['author_name']), style: const TextStyle(color: navy,fontSize: 16,fontWeight: FontWeight.w700)),
            Text('${value(p['course_name'])} · ${_timestamp(p['published_at'])}', style: const TextStyle(color: muted,fontSize: 12)),
          ])), if (p['is_read'] != true) Tooltip(message: t('Unread','غير مقروء'),child: const CircleAvatar(radius: 4,backgroundColor: blue))]),
        if (p['is_pinned'] == true || p['is_important'] == true) Padding(padding: const EdgeInsets.only(top: 12),child: Wrap(spacing: 8,runSpacing: 6,children: [
          if (p['is_pinned'] == true) _tag(Icons.push_pin_outlined,t('Pinned','مثبت'),blue),
          if (p['is_important'] == true) _tag(Icons.priority_high,t('Important','مهم'),const Color(0xFF9A3412))])),
        const SizedBox(height: 16), Text(value(p['title']),style: const TextStyle(color: navy,fontSize: 20,fontWeight: FontWeight.w800)),
        const SizedBox(height: 10), SelectableText(value(p['content']),style: const TextStyle(color: navy,fontSize: 15,height: 1.55)),
        if (a is List) ...a.whereType<Map>().map((row) => _attachmentTile(pid,Map<String,dynamic>.from(row))),
        const SizedBox(height: 14), Text(t('${id(p['like_count'])} likes','${id(p['like_count'])} إعجاب'),style: const TextStyle(color: muted,fontSize: 12)),
        const Divider(height: 18,color: line),
        Wrap(spacing: 12,runSpacing: 2,children: [
          _action(p,'liked',Icons.thumb_up_outlined,Icons.thumb_up,t('Like','إعجاب'),t('Liked','أعجبني')),
          _action(p,'saved',Icons.bookmark_border,Icons.bookmark,t('Save','حفظ'),t('Saved','محفوظ')),
          _action(p,'read',Icons.check_circle_outline,Icons.check_circle,t('Mark as read','تحديد كمقروء'),t('Read','مقروء')),
        ]),
      ])));
  }
  Widget _filters() => Container(padding: const EdgeInsets.all(16),decoration: BoxDecoration(color: Colors.white,border: Border.all(color: line),borderRadius: BorderRadius.circular(14)),child: Column(crossAxisAlignment: CrossAxisAlignment.start,children: [
    TextField(controller: _searchController,enabled: !_busy,maxLength: 200,onSubmitted: (_) => _apply(),
      decoration: InputDecoration(prefixIcon: const Icon(Icons.search),counterText: '',hintText: t('Search announcements...','ابحث في الإعلانات'),border: const OutlineInputBorder(),suffixIcon: IconButton(onPressed: _busy ? null : () => _apply(),icon: const Icon(Icons.arrow_forward)))),
    const SizedBox(height: 12),
    Wrap(spacing: 8,runSpacing: 8,children: [
      for (final f in {'all':t('All posts','كل الإعلانات'),'important':t('Important','مهمة'),'saved':t('Saved','محفوظة'),'unread':t('Unread','غير مقروءة')}.entries)
        ChoiceChip(label: Text(f.value),selected: _filter == f.key,onSelected: _busy ? null : (_) => _apply(filter:f.key)),
    ]), const SizedBox(height: 10),
    // Exact code works even when a course has no posts on the current page.
    Wrap(spacing: 10,runSpacing: 8,crossAxisAlignment: WrapCrossAlignment.center,children: [
      SizedBox(width: 210,child: TextField(controller: _courseController,enabled: !_busy,maxLength: 255,onSubmitted: (_) => _apply(),decoration: InputDecoration(counterText: '',labelText: t('Course code (optional)','رمز المقرر (اختياري)'),border: const OutlineInputBorder()))),
      PopupMenuButton<String>(enabled: !_busy,tooltip: t('My courses','مقرراتي'),onSelected: (code) { _courseController.text=code; _apply(course:code); },
        itemBuilder: (_) => [PopupMenuItem(value:'',child: Text(t('All courses','كل المقررات'))),
          for (final c in _courses.entries) PopupMenuItem(value:c.key,child: Text('${c.value} · ${c.key}'))],
        child: Padding(padding: const EdgeInsets.all(12),child: Row(mainAxisSize: MainAxisSize.min,children: [const Icon(Icons.menu_book,color:blue),const SizedBox(width:6),Text(t('My courses','مقرراتي')),const Icon(Icons.arrow_drop_down)]))),
      OutlinedButton(onPressed: _busy ? null : () => _apply(),child: Text(t('Apply','تطبيق'))),
      TextButton(onPressed: _busy ? null : () { _searchController.clear();_courseController.clear();_apply(filter:'all',course:''); },child: Text(t('Reset','إعادة ضبط'))),
    ]),
  ]));
  @override
  Widget build(BuildContext context) => Directionality(textDirection: widget.isArabic ? TextDirection.rtl : TextDirection.ltr,
    child: Scaffold(backgroundColor: const Color(0xFFF4F6F9), appBar: AppBar(backgroundColor: Colors.white,foregroundColor: navy,
      title: Text(t('Announcements','الإعلانات')),actions: [IconButton(tooltip:t('Refresh','تحديث'),onPressed:_busy ? null : () => _load(offset:0),icon:const Icon(Icons.refresh))]),
      body: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 880),child: ListView(padding: const EdgeInsets.all(24),children: [
        Text(_detailId == null ? t('Announcements','الإعلانات') : t('Announcement details','تفاصيل الإعلان'),style: const TextStyle(color:navy,fontWeight:FontWeight.w800,fontSize:28)),
        const SizedBox(height:6),Text(t('Stay connected with your instructors','ابق على تواصل مع مدرسي مقرراتك'),style:const TextStyle(color:muted)),
        const SizedBox(height:20),if (_detailId == null) ...[_filters(),const SizedBox(height:16)],
        if (_busy) const LinearProgressIndicator(minHeight:2),
        if (_error != null) Padding(padding:const EdgeInsets.symmetric(vertical:12),child: Row(children: [const Icon(Icons.info_outline,color:Colors.redAccent),const SizedBox(width:8),Expanded(child:Text(_error!)),TextButton(onPressed:_busy?null:()=>_load(offset:0),child:Text(t('Retry','إعادة المحاولة')))])),
        if (_loaded && _posts.isEmpty && !_busy && _error == null) Container(padding:const EdgeInsets.all(36),decoration:BoxDecoration(color:Colors.white,border:Border.all(color:line),borderRadius:BorderRadius.circular(14)),child:Column(children:[const Icon(Icons.campaign_outlined,size:48,color:muted),const SizedBox(height:12),Text(t('No announcements in this view','لا توجد إعلانات في هذا العرض'),style:const TextStyle(fontWeight:FontWeight.w600))])),
        ..._posts.map(_post),
        if (_loaded && _detailId == null) Wrap(spacing:12,crossAxisAlignment:WrapCrossAlignment.center,children:[
          OutlinedButton(onPressed:_busy||_offset==0?null:()=>_load(offset:_offset-limit),child:Text(t('Previous','السابق'))),
          OutlinedButton(onPressed:_busy||!_more?null:()=>_load(offset:_offset+limit),child:Text(t('Next','التالي'))),
          Text(t('Page ${_offset~/limit+1}','صفحة ${_offset~/limit+1}'),style:const TextStyle(color:muted)),
        ]),
      ])))));
}
