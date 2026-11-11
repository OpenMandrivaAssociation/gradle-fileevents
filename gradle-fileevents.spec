Name:		gradle-fileevents
Version:	0.2.8
Release:	1
Summary:	Native file-system watching for Gradle
Group:		Development/Java
License:	Apache-2.0
URL:		https://github.com/gradle/gradle-fileevents
Source0:	%{url}/archive/refs/tags/%{version}.tar.gz#/%{name}-%{version}.tar.gz
%ifarch aarch64
%global fe_plat aarch64-linux-gnu
%endif
%ifarch x86_64 znver1
%global fe_plat x86_64-linux-gnu
%endif
%{!?fe_plat:%{error:No gradle-fileevents library id for %{_arch}}}
# FileEvents maps linux-amd64 to x86_64-linux-gnu and linux-aarch64 to
# aarch64-linux-gnu. NativeLibraryLocator loads libgradle-fileevents.so
# from net/rubygrapefruit/platform/ under that triple.
BuildRequires:	java-current-devel
BuildRequires:	sysjar
BuildRequires:	javapackages-filesystem
BuildRequires:	clang
BuildRequires:	libstdc++-devel
BuildRequires:	binutils
BuildRequires:	mvn(net.rubygrapefruit:native-platform)
BuildRequires:	mvn(org.slf4j:slf4j-api) >= 2.0.17
BuildRequires:	mvn(com.google.code.findbugs:jsr305)
# The JNI library is packed inside the jar and loaded with System.load.
%global debug_package %{nil}
Requires:	libstdc++.so.6()(64bit)
Requires:	libgcc_s.so.1()(64bit)

%description
gradle-fileevents watches the file system through a JNI library built
from the C++ sources. The installed coordinate is
org.gradle.fileevents:gradle-fileevents at version %{version}.

%prep
%autosetup -n %{name}-%{version}
find . \( -name '*.jar' -o -name '*.class' -o -name '*.so' -o -name '*.node' -o -name '*.wasm' \) -delete

%build
export JAVA_HOME=%{_jvmdir}/java-openjdk
export PATH="$JAVA_HOME/bin:$PATH"
test -s %{_javadir}/rubygrapefruit-platform.jar
test -s %{_javadir}/slf4j-api.jar
test -s %{_javadir}/javax.annotation-3.0.2.jar

mkdir -p out/classes out/headers out/objs out/gen/org/gradle/fileevents/internal
cat > out/gen/org/gradle/fileevents/internal/FileEventsVersion.java <<END
package org.gradle.fileevents.internal;

public class FileEventsVersion {
    public static final String VERSION = "%{version}";
}
END
printf '%%s\n' '#define FILE_EVENTS_VERSION "%{version}"' > out/headers/fileevents_version.h

find src/main/java -name '*.java' > out/sources.list
echo out/gen/org/gradle/fileevents/internal/FileEventsVersion.java >> out/sources.list
CP="%{_javadir}/rubygrapefruit-platform.jar:%{_javadir}/slf4j-api.jar:%{_javadir}/javax.annotation-3.0.2.jar"
javac --release 8 -encoding UTF-8 -Xlint:-options -proc:none \
	-cp "$CP" -d out/classes -h out/headers @out/sources.list
javap -v -classpath out/classes org.gradle.fileevents.FileEvents | grep -F -q 'major version: 52'

cxx="clang++ %{optflags} -std=c++17 -fPIC -pthread -Wall -Wextra -Wformat=2 -Wno-format-nonliteral"
inc="-Iout/headers -Isrc/main/headers -I$JAVA_HOME/include -I$JAVA_HOME/include/linux"
i=0
for src in src/main/cpp/*.cpp; do
	$cxx $inc -c "$src" -o "$(printf 'out/objs/%02d.o' "$i")"
	i=$((i + 1))
done
test "$i" -ge 8
clang++ -shared %{build_ldflags} -pthread -ldl -o out/libgradle-fileevents.so out/objs/*.o
strip --strip-unneeded out/libgradle-fileevents.so

mkdir -p "out/jar/net/rubygrapefruit/platform/%{fe_plat}"
cp -a out/classes/. out/jar/
cp out/libgradle-fileevents.so "out/jar/net/rubygrapefruit/platform/%{fe_plat}/"
cat > out/manifest <<'END'
Manifest-Version: 1.0
Automatic-Module-Name: org.gradle.fileevents
END
jar cfm out/gradle-fileevents.jar out/manifest -C out/jar .
jar i out/gradle-fileevents.jar
jar tf out/gradle-fileevents.jar | grep -F -q "net/rubygrapefruit/platform/%{fe_plat}/libgradle-fileevents.so"

cat > out/gradle-fileevents.pom <<END
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>org.gradle.fileevents</groupId>
  <artifactId>gradle-fileevents</artifactId>
  <version>%{version}</version>
  <name>gradle-fileevents</name>
  <description>Native file-system watching for Gradle.</description>
  <url>https://github.com/gradle/gradle-fileevents</url>
  <licenses>
    <license>
      <name>Apache-2.0</name>
      <url>https://www.apache.org/licenses/LICENSE-2.0.txt</url>
      <distribution>repo</distribution>
    </license>
  </licenses>
  <dependencies>
    <dependency>
      <groupId>net.rubygrapefruit</groupId>
      <artifactId>native-platform</artifactId>
      <version>0.22.milestone.30</version>
    </dependency>
    <dependency>
      <groupId>org.slf4j</groupId>
      <artifactId>slf4j-api</artifactId>
      <version>2.0.17</version>
    </dependency>
    <dependency>
      <groupId>com.google.code.findbugs</groupId>
      <artifactId>jsr305</artifactId>
      <version>3.0.2</version>
    </dependency>
  </dependencies>
</project>
END

%install
sysjar install --buildroot %{buildroot} \
	--artifact out/gradle-fileevents.pom:out/gradle-fileevents.jar \
	--file-name gradle-fileevents \
	--filelist .mfiles

%check
export JAVA_HOME=%{_jvmdir}/java-openjdk
export PATH="$JAVA_HOME/bin:$PATH"
mkdir -p check
cat > check/Smoke.java <<'EOF'
import org.gradle.fileevents.FileEvents;
import org.gradle.fileevents.internal.AbstractNativeFileEventFunctions;
import org.gradle.fileevents.internal.LinuxFileEventFunctions;

import java.io.File;

public class Smoke {
    public static void main(String[] args) throws Exception {
        File extract = new File(args[1]);
        extract.mkdirs();
        FileEvents events = FileEvents.init(extract);
        LinuxFileEventFunctions functions = events.get(LinuxFileEventFunctions.class);
        String version = AbstractNativeFileEventFunctions.getVersion();
        System.out.println(args[0] + " " + version + " " + functions.getClass().getSimpleName());
    }
}
EOF
CP="out/gradle-fileevents.jar:%{_javadir}/rubygrapefruit-platform.jar:%{_javadir}/slf4j-api.jar:%{_javadir}/javax.annotation-3.0.2.jar"
javac --release 8 -encoding UTF-8 -Xlint:-options -proc:none -cp "$CP" -d check check/Smoke.java
java --enable-native-access=ALL-UNNAMED -cp "check:$CP" Smoke fe_ok check/extract > check.log
cat check.log
grep -F -q "fe_ok %{version} LinuxFileEventFunctions" check.log

%files -f .mfiles
%license LICENSE
%doc README.md
