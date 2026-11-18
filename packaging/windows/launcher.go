package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

//go:embed payload.zip
var payload []byte

func extract(root string) error {
	archive, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return err
	}
	for _, entry := range archive.File {
		name, err := filepath.Localize(entry.Name)
		if err != nil || !entry.Mode().IsRegular() {
			return fmt.Errorf("invalid file in package: %s", entry.Name)
		}
		path := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			return err
		}
		if err := writeEntry(path, entry); err != nil {
			return err
		}
	}
	return nil
}

func writeEntry(path string, entry *zip.File) error {
	input, err := entry.Open()
	if err != nil {
		return err
	}
	defer input.Close()
	output, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	_, copyErr := io.Copy(output, input)
	closeErr := output.Close()
	if copyErr != nil {
		return copyErr
	}
	return closeErr
}

func run(root string) error {
	runtime := filepath.Join(root, "runtime")
	cmd := exec.Command(filepath.Join(runtime, "pythonw.exe"), "-I", "-B", filepath.Join(root, "desktop.py"))
	cmd.Dir = root
	cmd.Env = append(os.Environ(),
		"QT_PLUGIN_PATH="+filepath.Join(runtime, "Lib", "site-packages", "PySide6", "plugins"),
		"QT_QPA_PLATFORM=windows")
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	output, err := cmd.CombinedOutput()
	if err != nil {
		diagnostic := strings.TrimSpace(string(output))
		if len(diagnostic) > 1200 {
			diagnostic = diagnostic[len(diagnostic)-1200:]
		}
		if diagnostic == "" {
			return err
		}
		return fmt.Errorf("%w\n%s", err, diagnostic)
	}
	return nil
}

func launch() error {
	if len(os.Args) == 3 && os.Args[1] == "--unpack" {
		root, err := filepath.Abs(os.Args[2])
		if err != nil {
			return err
		}
		if err := os.Mkdir(root, 0700); err != nil {
			return err
		}
		if err := extract(root); err != nil {
			_ = os.RemoveAll(root)
			return err
		}
		return nil
	}
	root, err := os.MkdirTemp("", "LeafCheck-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(root)
	if err := extract(root); err != nil {
		return err
	}
	return run(root)
}

func main() {
	if err := launch(); err != nil {
		title, _ := syscall.UTF16PtrFromString("LeafCheck")
		body, _ := syscall.UTF16PtrFromString("LeafCheck를 열 수 없습니다.\n\n" + strings.ReplaceAll(err.Error(), "\x00", ""))
		message := syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW")
		message.Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), 0x10)
		os.Exit(1)
	}
}
