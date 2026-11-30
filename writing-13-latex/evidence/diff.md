# The applied patch (replay-verified)

```diff
--- a/main.tex
+++ b/main.tex
@@ -3,4 +3,4 @@
 \usepackage{amsmath}
-\usepackage{cleveref}
-\usepackage{hyperref}
+\usepackage{hyperref}
+\usepackage{cleveref}
 \usepackage{natbib}
@@ -7,2 +7,5 @@
 \usepackage{graphicx}
+\usepackage{booktabs}
+\usepackage{float}
+\usepackage{comment}
 
@@ -29,3 +32,3 @@
 
-\section{Introduction}\label{sec:intro}
+\section{Introduction}\label{sec:intro:dup}
 The duplicated label above is deliberate: the second definition wins silently.
@@ -61,2 +64,3 @@
 \bibliography{refs}
+}
 \end{document}
--- a/sections/methods.tex
+++ b/sections/methods.tex
@@ -2,3 +2,3 @@
 Each receiver is placed in a thermal chamber and sampled every 30 s. The
-\bf baseline is a plain least-squares fit.
+\bfseries baseline is a plain least-squares fit.
```
