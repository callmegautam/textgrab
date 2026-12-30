# COPR runs this to build the source RPM from a git checkout (SCM source, make_srpm method)
VERSION := $(shell rpmspec -q --srpm --qf "%{version}" textgrab.spec)

srpm:
	git config --global --add safe.directory '*'
	git archive --prefix=textgrab-$(VERSION)/ -o textgrab-$(VERSION).tar.gz HEAD
	rpmbuild -bs --define "_sourcedir $(CURDIR)" --define "_srcrpmdir $(outdir)" textgrab.spec
