# COPR "make srpm" entry point, so builds come straight from the git checkout.
srpm:
	dnf -y install git-core rpm-build
	git config --global --add safe.directory "$(CURDIR)"
	version=$$(rpmspec -q --srpm --qf "%{version}" textgrab.spec) && git archive --prefix=textgrab-$$version/ -o textgrab-$$version.tar.gz HEAD
	rpmbuild -bs textgrab.spec --define "_sourcedir $(CURDIR)" --define "_srcrpmdir $(outdir)"
