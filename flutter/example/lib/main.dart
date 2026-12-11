import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:wasla/wasla.dart';

void main() => runApp(const WaslaExampleApp());

class WaslaExampleApp extends StatelessWidget {
  const WaslaExampleApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Wasla example',
        theme: ThemeData(colorSchemeSeed: Colors.teal, useMaterial3: true),
        home: const HomePage(),
      );
}

class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  WaslaRegistration? _registration;
  WaslaProvider? _provider;
  String? _error;
  final _log = <String>[];
  final _subs = <StreamSubscription<Object?>>[];

  @override
  void initState() {
    super.initState();
    _subs
      ..add(Wasla.onTokenRefresh.listen((reg) => setState(() => _registration = reg)))
      ..add(Wasla.onMessage.listen((m) => _add('message: ${m.title ?? ''} ${m.data}')))
      ..add(Wasla.onOpened.listen((m) => _add('opened: ${m.id} ${m.data}')));
    _start();
  }

  Future<void> _start() async {
    try {
      _provider = await Wasla.detectProvider();
      final initial = await Wasla.getInitialMessage();
      if (initial != null) _add('launched from: ${initial.id} ${initial.data}');
      final reg = await Wasla.init();
      setState(() => _registration = reg);
    } on PlatformException catch (e) {
      setState(() => _error = '${e.code}: ${e.message}');
    }
  }

  void _add(String line) => setState(() => _log.insert(0, line));

  @override
  void dispose() {
    for (final s in _subs) {
      s.cancel();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reg = _registration;
    return Scaffold(
      appBar: AppBar(title: const Text('Wasla · واصلة')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          ListTile(title: const Text('Provider'), subtitle: Text(_provider?.name ?? '…')),
          if (_error != null) ListTile(title: const Text('Error'), subtitle: Text(_error!)),
          if (reg != null)
            ListTile(
              title: const Text('Registration (send this to your server)'),
              subtitle: SelectableText(reg.toJson().toString()),
              trailing: IconButton(
                icon: const Icon(Icons.copy),
                onPressed: () => Clipboard.setData(ClipboardData(text: reg.token)),
              ),
            ),
          const Divider(),
          for (final line in _log) ListTile(dense: true, title: Text(line)),
        ],
      ),
    );
  }
}
