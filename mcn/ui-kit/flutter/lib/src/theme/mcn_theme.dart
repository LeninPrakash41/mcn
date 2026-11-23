import 'package:flutter/material.dart';
import 'mcn_colors.dart';

/// MCN Theme configuration for Flutter applications
class MCNTheme {
  static ThemeData light() {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      primaryColor: MCNColors.accent,
      scaffoldBackgroundColor: MCNColors.background,
      colorScheme: const ColorScheme.light(
        primary: MCNColors.accent,
        onPrimary: Colors.white,
        surface: MCNColors.surface,
        onSurface: MCNColors.text,
        error: MCNColors.red,
        onError: Colors.white,
      ),
      fontFamily: 'Inter',
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.white,
        foregroundColor: MCNColors.text,
        elevation: 0,
        scrolledUnderElevation: 0,
        titleTextStyle: TextStyle(
          color: MCNColors.text,
          fontSize: 16,
          fontWeight: FontWeight.w600,
        ),
      ),
      cardTheme: CardTheme(
        color: Colors.white,
        elevation: 0,
        shape: RoundedRectangleBorder(
          side: const BorderSide(color: MCNColors.border),
          borderRadius: BorderRadius.circular(10),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(7),
          borderSide: const BorderSide(color: MCNColors.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(7),
          borderSide: const BorderSide(color: MCNColors.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(7),
          borderSide: const BorderSide(color: MCNColors.accent, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(7),
          borderSide: const BorderSide(color: MCNColors.red),
        ),
      ),
    );
  }

  static ThemeData dark() {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      primaryColor: MCNColors.accent,
      scaffoldBackgroundColor: MCNColors.darkBg,
      colorScheme: const ColorScheme.dark(
        primary: MCNColors.accent,
        onPrimary: Colors.white,
        surface: MCNColors.darkSurface,
        onSurface: MCNColors.darkText,
        error: MCNColors.red,
        onError: Colors.white,
      ),
      fontFamily: 'Inter',
      cardTheme: CardTheme(
        color: MCNColors.darkSurface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          side: const BorderSide(color: MCNColors.darkBorder),
          borderRadius: BorderRadius.circular(10),
        ),
      ),
    );
  }
}
