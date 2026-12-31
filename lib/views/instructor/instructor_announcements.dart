import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../services/api_service.dart';

typedef AnnouncementRow = Map<String, dynamic>;
String av(dynamic v) => v?.toString() ?? '';
List<AnnouncementRow> announcementRows(dynamic v) {
  if (v is! List) throw const FormatException('Invalid response list');
  return v.map((e) => Map<String, dynamic>.from(e as Map)).toList();
}

class InstructorAnnouncementApi {
  final String token;
  const InstructorAnnouncementApi(this.token);
  Future<AnnouncementRow> request(String suffix, {String method = 'GET',
    Map<String, String>? query, AnnouncementRow? body, List<int>? bytes,
    String? mime}) async {
    final uri = Uri.parse('${ApiService.baseUrl}/instructors/me/announcements$suffix')
        .replace(queryParameters: query);
    final req = http.Request(method, uri);
    req.followRedirects = false;
    req.headers.addAll({'Authorization': 'Bearer $token', 'Accept': 'application/json'});
    if (body != null) {
      req.headers['Content-Type'] = 'application/json; charset=utf-8';
      req.bodyBytes = utf8.encode(jsonEncode(body));
    } else if (bytes != null) {
      req.headers['Content-Type'] = mime!;
      req.bodyBytes = bytes;
    }
    final client = http.Client();
    try {
      final res = await (() async => http.Response.fromStream(await client.send(req)))()
          .timeout(const Duration(seconds: 60));
      if (res.statusCode == 401) throw Exception('Session expired. Sign in again.');
      if (res.statusCode == 403) throw Exception('Access denied.');
      if (res.statusCode < 200 || res.statusCode >= 300) {
        String detail = '';
        try { final data = jsonDecode(utf8.decode(res.bodyBytes));
          if (data is Map && data['detail'] is String) detail = data['detail'] as String;
        } catch (_) { /* Non-JSON response. */ }
        throw Exception('Request failed (${res.statusCode})${detail.isEmpty ? '' : ': $detail'}');
      }
      final data = jsonDecode(utf8.decode(res.bodyBytes));
      if (data is! Map) throw const FormatException('Invalid response');
      return Map<String, dynamic>.from(data);
    } finally { client.close(); }
  }
  Future<List<AnnouncementRow>> assignments() async => announcementRows((await request('/assignments'))['assignments']);
  Future<List<AnnouncementRow>> posts(int offset) async => announcementRows((await request('', query: {'limit':'20','offset':'$offset'}))['posts']);
  Future<List<AnnouncementRow>> attachments(String id) async => announcementRows((await request('/$id/attachments'))['attachments']);
  Future<AnnouncementRow> create(AnnouncementRow values) => request('', method:'POST', body:values);
  Future<AnnouncementRow> edit(String id, AnnouncementRow values) => request('/$id', method:'PATCH', body:values);
  Future<AnnouncementRow> transition(String id, String action) => request('/$id/$action', method:'POST');
  Future<AnnouncementRow> statistics(String id) => request('/$id/statistics');
  Future<AnnouncementRow> addLink(String id,String name,String url) => request('/$id/attachments/link',method:'POST',body:{'file_name':name,'url':url});
  Future<AnnouncementRow> remove(String id,String attachment) => request('/$id/attachments/$attachment',method:'DELETE');
  Future<AnnouncementRow> upload(String id,String path) async {
    final file = File(path);
    final name = file.uri.pathSegments.last;
    final lower = name.toLowerCase();
    final mime = lower.endsWith('.pdf') ? 'application/pdf' : lower.endsWith('.png') ? 'image/png' : (lower.endsWith('.jpg') || lower.endsWith('.jpeg')) ? 'image/jpeg' : null;
    if (mime == null) throw Exception('Choose a PDF, PNG or JPEG file.');
    final length = await file.length();
    if (length < 1 || length > 10*1024*1024) throw Exception('Files must be between 1 byte and 10 MB.');
    final bytes = await file.readAsBytes();
    if (bytes.length > 10*1024*1024) throw Exception('File exceeds 10 MB.');
    return request('/$id/attachments/file', method:'POST', query:{'file_name':name}, bytes:bytes,mime:mime);
  }
}

List<AnnouncementRow> uniqueCourses(List<AnnouncementRow> rows) {
  final result = <String, AnnouncementRow>{};
  for (final r in rows) { result[jsonEncode([r['timetable_id'],r['course_id']])] = r; }
  return result.values.toList();
}
String courseKey(AnnouncementRow r) => jsonEncode([r['timetable_id'],r['course_id']]);
String courseLabel(AnnouncementRow r) => '${av(r['course_name'])} · ${av(r['course_id'])} · ${av(r['semester'])}';

class InstructorAnnouncements extends StatefulWidget {
  final String accessToken;
  const InstructorAnnouncements({super.key, required this.accessToken});
  @override
  State<InstructorAnnouncements> createState() => _InstructorAnnouncementsState();
}
class _InstructorAnnouncementsState extends State<InstructorAnnouncements> {
  static const blue = Color(0xFF1E6091);
  static const navy = Color(0xFF152542);
  late final api = InstructorAnnouncementApi(widget.accessToken);
  final title = TextEditingController(), content = TextEditingController();
  List<AnnouncementRow> courses = [], posts = [], attachments = [];
  AnnouncementRow? editing;
  String? selection, error, notice;
  bool busy = false, loaded = false, important = false, pinned = false, notify = true;
  int offset = 0;
  String get status => av(editing?['status']);
  String get postId => av(editing?['post_id']);
  bool get draft => status == 'draft';
  @override
  void initState() { super.initState(); refresh(); }
  @override
  void dispose() { title.dispose(); content.dispose(); super.dispose(); }
  Future<void> run(Future<void> Function() work) async {
    if (busy || !mounted) return;
    setState(() {busy = true; error = null; notice = null;});
    try { await work(); }
    catch (e) { if (mounted) setState(() => error = e.toString()); }
    finally { if (mounted) setState(() => busy = false); }
  }
  Future<void> fetchPosts([int? next]) async {
    final target = next ?? offset;
    final result = await api.posts(target);
    if (!mounted) return;
    setState(() {posts = result; offset = target; loaded = true;});
  }
  Future<void> refresh() => run(() async {
    final result = uniqueCourses(await api.assignments());
    if (!mounted) return;
    setState(() {courses = result; if (!courses.any((c) => courseKey(c)==selection)) selection = null;});
    await fetchPosts();
  });
  void apply(AnnouncementRow p) {
    editing = p; selection = courseKey(p); title.text = av(p['title']); content.text = av(p['content']);
    important = p['is_important']==true; pinned = p['is_pinned']==true; notify = p['notify_students']==true;
  }
  void clear() { setState(() {editing=null; selection=null; title.clear(); content.clear(); attachments=[]; important=false; pinned=false; notify=true; error=null; notice=null;}); }
  Future<bool> confirm(String message) async => (await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Confirm action'),content:Text(message),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]))) == true;
  Future<void> open(AnnouncementRow p) async {
    if (!await confirm('Open this post? Any unsaved changes in the editor will be discarded.')) return;
    if (!mounted) return;
    await run(() async {
      final id = av(p['post_id']); final data = await api.request('/$id'); final files = await api.attachments(id);
      if (mounted) setState(() {apply(data); attachments=files;});
    });
  }
  AnnouncementRow fields() {
    final t = title.text.trim(), c = content.text.trim();
    if (t.isEmpty || c.isEmpty || t.length>200 || c.length>20000) throw Exception('Enter a title and content within the character limits.');
    return {'title':t,'content':c,'is_important':important,'is_pinned':pinned,'notify_students':notify};
  }
  Future<void> save() => run(() async {
    final values=fields();
    final AnnouncementRow result;
    if (editing == null) {
      AnnouncementRow? choice;
      for (final r in courses) { if (courseKey(r)==selection) { choice=r; break; } }
      if (choice==null) throw Exception('Select an assigned course.');
      result=await api.create({...values,'course_id':choice['course_id'],'timetable_id':choice['timetable_id']});
    } else { result=await api.edit(postId,values); }
    if (!mounted) return;
    setState(() {apply(result); notice=result['status']=='draft'?'Draft saved. Not visible to students yet.':'Published post updated.';});
    await fetchPosts(0);
  });
  Future<void> transition(String action) async {
    final message=action=='publish'?'Publish the saved draft to all enrolled students in this course? Notifications will follow the saved preference. Unsaved edits are not included.':'Withdraw this published announcement? Students will no longer have access.';
    if (!await confirm(message) || !mounted) return;
    await run(() async {
      final result=await api.transition(postId,action);
      if (!mounted) return;
      setState(() {apply(result); notice=action=='publish'?'Announcement published.':'Announcement withdrawn.';});
      await fetchPosts(0);
    });
  }
  Future<void> addFile() async {
    final path=await prompt('Attach a file','Full local file path (PDF, PNG, JPEG)');
    if (!mounted || path==null || path.trim().isEmpty) return;
    await run(() async {final value=path.trim(); final cleaned=value.startsWith('"') && value.endsWith('"') && value.length>1 ? value.substring(1,value.length-1):value; await api.upload(postId,cleaned); final files=await api.attachments(postId); if(mounted) setState(()=>attachments=files);});
  }
  Future<String?> prompt(String heading,String hint) async {
    String value='';
    return showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:Text(heading),content:SizedBox(width:480,child:TextField(onChanged:(v)=>value=v,decoration:InputDecoration(hintText:hint,border:const OutlineInputBorder()))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,value),child:const Text('Add'))]));
  }
  Future<void> addLink() async {
    final url=await prompt('Attach a link','https://...');
    if (!mounted || url==null) return;
    final name=await prompt('Link label','e.g. Lecture resources');
    if (!mounted || name==null) return;
    await run(() async {await api.addLink(postId,name.trim(),url.trim()); final files=await api.attachments(postId); if(mounted) setState(()=>attachments=files);});
  }
  Future<void> removeFile(AnnouncementRow a) async {
    if (!await confirm('Remove ${av(a['file_name'])} from this draft?') || !mounted) return;
    await run(() async {await api.remove(postId,av(a['attachment_id'])); final files=await api.attachments(postId); if(mounted) setState(()=>attachments=files);});
  }
  Future<void> stats(AnnouncementRow p) => run(() async {
    final data=await api.statistics(av(p['post_id']));
    if (!mounted) return;
    await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:Text('Engagement · ${av(p['title'])}'),content:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[Text('Likes: ${av(data['like_count'])}'),Text('Saved: ${av(data['save_count'])}'),Text('Read: ${av(data['read_count'])}')]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));
  });
  Widget panel(List<Widget> children)=>Container(padding:const EdgeInsets.all(20),decoration:BoxDecoration(color:Colors.white,borderRadius:BorderRadius.circular(16),border:Border.all(color:const Color(0xFFE2E8F0))),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:children));
  Widget editor() {
    final canEdit=!busy && status!='withdrawn';
    return panel([
      Row(children:[Expanded(child:Text(editing==null?'Create announcement':'Manage ${status.isEmpty?'post':status}',style:const TextStyle(fontSize:22,fontWeight:FontWeight.bold,color:navy))),TextButton(onPressed:busy?null:() async {if(await confirm('Start a new post? Unsaved changes will be discarded.') && mounted) clear();},child:const Text('New post'))]),
      const SizedBox(height:14),
      if(editing==null) DropdownButtonFormField<String>(key: ValueKey(selection), initialValue: courses.any((r)=>courseKey(r)==selection)?selection:null,isExpanded:true,decoration:const InputDecoration(labelText:'Assigned course',border:OutlineInputBorder()),items:courses.map((r)=>DropdownMenuItem(value:courseKey(r),child:Text(courseLabel(r),overflow:TextOverflow.ellipsis))).toList(),onChanged:canEdit?(v)=>setState(()=>selection=v):null)
      else Text(courseLabel(editing!),style:const TextStyle(fontWeight:FontWeight.w600)),
      const SizedBox(height:12),
      Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:const Color(0xFFEAF3FA),borderRadius:BorderRadius.circular(10)),child:const Row(children:[Icon(Icons.groups,color:blue),SizedBox(width:12),Expanded(child:Text('Audience: all students enrolled in this course in the selected academic period.'))])),
      const SizedBox(height:16),TextField(controller:title,enabled:canEdit,maxLength:200,decoration:const InputDecoration(labelText:'Post title',border:OutlineInputBorder())),
      TextField(controller:content,enabled:canEdit,maxLines:6,maxLength:20000,decoration:const InputDecoration(labelText:'Announcement content',alignLabelWithHint:true,border:OutlineInputBorder())),
      CheckboxListTile(contentPadding:EdgeInsets.zero,value:important,onChanged:canEdit?(v)=>setState(()=>important=v??false):null,title:const Text('Mark as important')),
      CheckboxListTile(contentPadding:EdgeInsets.zero,value:pinned,onChanged:canEdit?(v)=>setState(()=>pinned=v??false):null,title:const Text('Pin announcement')),
      CheckboxListTile(contentPadding:EdgeInsets.zero,value:notify,onChanged:canEdit && (editing==null || draft)?(v)=>setState(()=>notify=v??false):null,title:const Text('Notify students on publication')),
      const Divider(),const Text('Attachments',style:TextStyle(fontWeight:FontWeight.bold)),
      const SizedBox(height:6),Text(editing==null?'Save a draft before adding files or links.':'PDF, PNG, JPEG or HTTPS links · up to 5 attachments · 10 MB per file · 25 MB total.'),
      for(final a in attachments) ListTile(contentPadding:EdgeInsets.zero,leading:Icon(a['attachment_type']=='link'?Icons.link:Icons.attach_file,color:blue),title:Text(av(a['file_name'])),subtitle:Text(av(a['attachment_type'])),trailing:draft?IconButton(tooltip:'Remove attachment',onPressed:busy?null:()=>removeFile(a),icon:const Icon(Icons.delete_outline)):null),
      if(draft) Wrap(spacing:10,children:[OutlinedButton.icon(onPressed:busy?null:addFile,icon:const Icon(Icons.attach_file),label:const Text('Add file by path')),OutlinedButton.icon(onPressed:busy?null:addLink,icon:const Icon(Icons.link),label:const Text('Add link'))]),
      const SizedBox(height:16),Wrap(spacing:10,runSpacing:8,children:[if(canEdit) FilledButton.icon(onPressed:save,icon:const Icon(Icons.save_outlined),label:Text(editing==null?'Save draft':'Save changes')),if(draft) FilledButton.icon(onPressed:busy?null:()=>transition('publish'),icon:const Icon(Icons.send),label:const Text('Publish saved draft')),if(status=='published') OutlinedButton(onPressed:busy?null:()=>transition('withdraw'),child:const Text('Withdraw post'))])
    ]);
  }
  Widget postList()=>panel([
    const Text('My announcements',style:TextStyle(fontSize:22,fontWeight:FontWeight.bold,color:navy)),const SizedBox(height:10),
    if(loaded && posts.isEmpty) const Padding(padding:EdgeInsets.all(24),child:Text('No posts on this page. Create a draft to get started.')),
    for(final p in posts) Container(padding:const EdgeInsets.symmetric(vertical:14),decoration:const BoxDecoration(border:Border(bottom:BorderSide(color:Color(0xFFE2E8F0)))),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(av(p['status']).toUpperCase(),style:const TextStyle(color:blue,fontSize:11,fontWeight:FontWeight.bold)),const SizedBox(height:4),Text(av(p['title']),style:const TextStyle(fontWeight:FontWeight.bold,fontSize:17)),Text(courseLabel(p),style:const TextStyle(color:Colors.black54,fontSize:12)),const SizedBox(height:8),Text(av(p['content']),maxLines:3,overflow:TextOverflow.ellipsis),Wrap(spacing:8,children:[TextButton.icon(onPressed:busy?null:()=>open(p),icon:const Icon(Icons.edit_outlined),label:const Text('Open')),TextButton.icon(onPressed:busy?null:()=>stats(p),icon:const Icon(Icons.bar_chart),label:const Text('Statistics'))])])),
    Wrap(spacing:8,children:[TextButton(onPressed:busy||offset==0?null:()=>run(()=>fetchPosts(offset-20)),child:const Text('Previous')),TextButton(onPressed:busy||posts.length<20?null:()=>run(()=>fetchPosts(offset+20)),child:const Text('Next'))])
  ]);
  @override
  Widget build(BuildContext context)=>Scaffold(backgroundColor:const Color(0xFFF8FAFC),appBar:AppBar(title:const Text('Announcement Management'),backgroundColor:blue,foregroundColor:Colors.white,actions:[IconButton(onPressed:busy?null:refresh,tooltip:'Refresh',icon:const Icon(Icons.refresh))]),body:Center(child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:1250),child:ListView(padding:const EdgeInsets.all(20),children:[const Text('Course communication',style:TextStyle(color:navy,fontSize:30,fontWeight:FontWeight.w800)),const Text('Create, publish and manage your academic announcements.'),const SizedBox(height:16),if(busy) const LinearProgressIndicator(),if(error!=null) Padding(padding:const EdgeInsets.all(12),child:Text(error!,style:const TextStyle(color:Colors.redAccent))),if(notice!=null) Padding(padding:const EdgeInsets.all(12),child:Text(notice!,style:const TextStyle(color:Colors.green))),LayoutBuilder(builder:(ctx,c)=>c.maxWidth>=900?Row(crossAxisAlignment:CrossAxisAlignment.start,children:[Expanded(flex:6,child:editor()),const SizedBox(width:16),Expanded(flex:4,child:postList())]):Column(children:[editor(),const SizedBox(height:16),postList()]))]))));
}
